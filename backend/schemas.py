from pydantic import BaseModel, EmailStr
from typing import List, Optional
from datetime import datetime

# User Schemas
class UserBase(BaseModel):
    email: EmailStr
    name: Optional[str] = None

class UserCreate(UserBase):
    password: str

class UserUpdate(BaseModel):
    name: Optional[str] = None
    password: Optional[str] = None

class UserResponse(UserBase):
    id: int
    created_at: datetime
    class Config:
        from_attributes = True

# Token
class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    email: Optional[str] = None

# Flashcard
class FlashcardBase(BaseModel):
    front: str
    back: str

class FlashcardCreate(FlashcardBase):
    pass

class FlashcardResponse(FlashcardBase):
    id: int
    set_id: int
    is_learned: int = 0
    class Config:
        from_attributes = True

# Question
class QuestionBase(BaseModel):
    text: str
    option_a: str
    option_b: str
    option_c: str
    option_d: str
    correct_option: str
    explanation: Optional[str] = None

class QuestionCreate(QuestionBase):
    pass

class QuestionResponse(QuestionBase):
    id: int
    quiz_id: int
    class Config:
        from_attributes = True

# Flashcard Set
class FlashcardSetBase(BaseModel):
    title: str

class FlashcardSetCreate(FlashcardSetBase):
    pass

class FlashcardSetResponse(FlashcardSetBase):
    id: int
    user_id: int
    note_id: Optional[int] = None
    created_at: datetime
    cards: List[FlashcardResponse] = []
    class Config:
        from_attributes = True

# Note
class NoteBase(BaseModel):
    title: str
    content: str

class NoteCreate(NoteBase):
    pass

class NoteResponse(NoteBase):
    id: int
    user_id: int
    created_at: datetime
    flashcard_sets: List[FlashcardSetResponse] = []
    class Config:
        from_attributes = True

# Quiz
class QuizBase(BaseModel):
    title: str
    score: Optional[int] = None

class QuizCreate(QuizBase):
    set_id: int

class QuizResponse(QuizBase):
    id: int
    set_id: int
    score: Optional[int]
    questions: List[QuestionResponse] = []
    class Config:
        from_attributes = True
