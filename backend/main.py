from fastapi import FastAPI, Depends, HTTPException, status, UploadFile, File, Form
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from fastapi.middleware.cors import CORSMiddleware
from typing import Optional, List
from sqlalchemy import text
import models, schemas, database, gemini_service, auth

models.Base.metadata.create_all(bind=database.engine)

app = FastAPI(title="StudySnap API")

@app.on_event("startup")
def startup_event():
    with database.engine.connect() as conn:
        try:
            conn.execute(text("ALTER TABLE questions ADD COLUMN explanation TEXT NULL;"))
            conn.commit()
        except Exception:
            conn.rollback() # rollback aborted transaction
        try:
            conn.execute(text("ALTER TABLE flashcards ADD COLUMN is_learned INTEGER DEFAULT 0;"))
            conn.commit()
        except Exception:
            conn.rollback() # rollback aborted transaction


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], 
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def read_root():
    return {"message": "Welcome to StudySnap API"}

# Auth Endpoints
@app.post("/register", response_model=schemas.UserResponse)
def register_user(user: schemas.UserCreate, db: Session = Depends(database.get_db)):
    db_user = db.query(models.User).filter(models.User.email == user.email).first()
    if db_user:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    hashed_password = auth.get_password_hash(user.password)
    new_user = models.User(email=user.email, hashed_password=hashed_password, name=user.name)
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user

@app.post("/login", response_model=schemas.Token)
def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(database.get_db)):
    user = db.query(models.User).filter(models.User.email == form_data.username).first()
    if not user or not auth.verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token = auth.create_access_token(data={"sub": user.email})
    return {"access_token": access_token, "token_type": "bearer"}

@app.get("/users/me", response_model=schemas.UserResponse)
def read_users_me(current_user: models.User = Depends(auth.get_current_user)):
    return current_user

@app.put("/users/me", response_model=schemas.UserResponse)
def update_users_me(user_update: schemas.UserUpdate, current_user: models.User = Depends(auth.get_current_user), db: Session = Depends(database.get_db)):
    if user_update.name is not None:
        current_user.name = user_update.name
    if user_update.password is not None and user_update.password.strip():
        current_user.hashed_password = auth.get_password_hash(user_update.password)
    db.commit()
    db.refresh(current_user)
    return current_user

@app.get("/users/me/activity")
def get_user_activity(current_user: models.User = Depends(auth.get_current_user), db: Session = Depends(database.get_db)):
    sets = db.query(models.FlashcardSet.created_at).filter(models.FlashcardSet.user_id == current_user.id).all()
    # Group by date string YYYY-MM-DD
    from datetime import datetime
    activity_map = {}
    dates = []
    
    for (created_at,) in sets:
        if created_at:
            date_str = created_at.strftime('%Y-%m-%d')
            activity_map[date_str] = activity_map.get(date_str, 0) + 1
            dates.append(created_at.date())
    
    # Calculate streak
    streak = 0
    if dates:
        dates = sorted(list(set(dates)), reverse=True)
        today = datetime.now().date()
        current_date = dates[0]
        
        # Check if latest activity is today or yesterday
        if (today - current_date).days <= 1:
            streak = 1
            for i in range(1, len(dates)):
                if (dates[i-1] - dates[i]).days == 1:
                    streak += 1
                else:
                    break
                    
    return {
        "activity": [{"date": k, "count": v} for k, v in activity_map.items()],
        "streak": streak
    }

# Core Feature Endpoint (Upload Note/Image)
@app.post("/upload/")
async def upload_note(
    text_content: str = Form(""),
    files: List[UploadFile] = File(None),
    difficulty: str = Form("medium"),
    num_cards: int = Form(10),
    is_demo: bool = Form(False),
    db: Session = Depends(database.get_db),
    current_user: Optional[models.User] = Depends(auth.get_current_user_optional)
):
    if not text_content and not files:
        raise HTTPException(status_code=400, detail="Must provide text content or image files")

    image_bytes_list = []
    title = "Scanned Note"
    
    if files:
        for f in files:
            content = await f.read()
            if content:
                image_bytes_list.append(content)
        if files[0].filename:
            title = files[0].filename
    
    if text_content and not files:
        title = text_content[:20] + "..."
        
    # Generate data using Gemini 1.5 Flash
    try:
        flashcards_data = gemini_service.generate_flashcards(
            note_content=text_content, 
            image_bytes_list=image_bytes_list, 
            difficulty=difficulty, 
            num_cards=num_cards
        )
        quiz_data = gemini_service.generate_quiz(
            note_content=text_content, 
            image_bytes_list=image_bytes_list, 
            difficulty=difficulty, 
            num_cards=min(num_cards, 10) # limit quiz questions
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal Server Error during AI generation: {str(e)}")

    if not flashcards_data:
        raise HTTPException(status_code=400, detail="AI returned empty flashcards data. Ensure the API key is correct and valid content was provided.")

    if is_demo or not current_user:
        # Return generated data without saving to DB
        return {
            "demo_mode": True,
            "flashcards": flashcards_data,
            "quiz": quiz_data
        }

    # Save to Database for Authenticated Users
    db_note = models.Note(title=title, content=text_content, user_id=current_user.id)
    db.add(db_note)
    db.commit()
    db.refresh(db_note)

    # Create flashcard set
    fc_set = models.FlashcardSet(title=title + " Flashcards", user_id=current_user.id, note_id=db_note.id)
    db.add(fc_set)
    db.commit()
    db.refresh(fc_set)

    # Add flashcards
    for card in flashcards_data:
        db_card = models.Flashcard(front=card.get("front", ""), back=card.get("back", ""), set_id=fc_set.id)
        db.add(db_card)
    
    # Create quiz
    db_quiz = models.Quiz(title=title + " Quiz", set_id=fc_set.id)
    db.add(db_quiz)
    db.commit()
    db.refresh(db_quiz)

    # Add questions
    for q in quiz_data:
        db_question = models.Question(
            text=q.get("text", ""),
            option_a=q.get("option_a", ""),
            option_b=q.get("option_b", ""),
            option_c=q.get("option_c", ""),
            option_d=q.get("option_d", ""),
            correct_option=q.get("correct_option", "A"),
            explanation=q.get("explanation", ""),
            quiz_id=db_quiz.id
        )
        db.add(db_question)

    db.commit()
    
    # Return standard response containing the new set_id
    return {
        "demo_mode": False,
        "set_id": fc_set.id,
        "note_id": db_note.id
    }

@app.get("/sets/", response_model=list[schemas.FlashcardSetResponse])
def get_sets(current_user: models.User = Depends(auth.get_current_user), db: Session = Depends(database.get_db)):
    return db.query(models.FlashcardSet).filter(models.FlashcardSet.user_id == current_user.id).all()

@app.get("/quizzes/{set_id}", response_model=list[schemas.QuizResponse])
def get_quizzes_by_set(set_id: int, current_user: models.User = Depends(auth.get_current_user), db: Session = Depends(database.get_db)):
    # Verify ownership
    fc_set = db.query(models.FlashcardSet).filter(models.FlashcardSet.id == set_id).first()
    if not fc_set or fc_set.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Set not found")
        
    return db.query(models.Quiz).filter(models.Quiz.set_id == set_id).all()

@app.delete("/sets/{set_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_set(set_id: int, current_user: models.User = Depends(auth.get_current_user), db: Session = Depends(database.get_db)):
    fc_set = db.query(models.FlashcardSet).filter(models.FlashcardSet.id == set_id).first()
    if not fc_set or fc_set.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Set not found")
    
    db.delete(fc_set)
    db.commit()
    return None

@app.post("/flashcards/{card_id}/learn")
def mark_card_learned(card_id: int, current_user: models.User = Depends(auth.get_current_user), db: Session = Depends(database.get_db)):
    card = db.query(models.Flashcard).join(models.FlashcardSet).filter(
        models.Flashcard.id == card_id, 
        models.FlashcardSet.user_id == current_user.id
    ).first()
    if not card:
        raise HTTPException(status_code=404, detail="Card not found")
    
    card.is_learned = 1
    db.commit()
    return {"success": True}

@app.post("/sets/{set_id}/reset")
def reset_set_progress(set_id: int, current_user: models.User = Depends(auth.get_current_user), db: Session = Depends(database.get_db)):
    fc_set = db.query(models.FlashcardSet).filter(models.FlashcardSet.id == set_id).first()
    if not fc_set or fc_set.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Set not found")
        
    db.query(models.Flashcard).filter(models.Flashcard.set_id == set_id).update({"is_learned": 0})
    db.commit()
    return {"success": True}
