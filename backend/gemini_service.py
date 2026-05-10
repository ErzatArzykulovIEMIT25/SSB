import os
import google.generativeai as genai
import json
import PIL.Image
import io

def init_gemini():
    api_key = os.getenv("GEMINI_API_KEY") 
    genai.configure(api_key=api_key)

def process_gemini_request(prompt: str, image_bytes_list: list[bytes] = None) -> str:
    init_gemini()
    model = genai.GenerativeModel('gemini-3.1-flash-lite')
    
    contents = [prompt]
    if image_bytes_list:
        for image_bytes in image_bytes_list:
            try:
                img = PIL.Image.open(io.BytesIO(image_bytes))
                if img.mode in ('RGBA', 'P'):
                    img = img.convert('RGB')
                contents.append(img)
            except Exception as e:
                raise ValueError(f"Failed to process image: {str(e)}")
            
    safety_settings = [
        {"category": "HARM_CATEGORY_HARASSMENT", "threshold": "BLOCK_NONE"},
        {"category": "HARM_CATEGORY_HATE_SPEECH", "threshold": "BLOCK_NONE"},
        {"category": "HARM_CATEGORY_SEXUALLY_EXPLICIT", "threshold": "BLOCK_NONE"},
        {"category": "HARM_CATEGORY_DANGEROUS_CONTENT", "threshold": "BLOCK_NONE"}
    ]
        
    try:
        response = model.generate_content(
            contents,
            safety_settings=safety_settings,
            generation_config={"response_mime_type": "application/json"}
        )
        return response.text
    except Exception as e:
        raise ValueError(f"Gemini API Error: {str(e)}")

import re

def extract_json_data(response_text: str):
    # Clean up markdown formatting if Gemini returns it
    cleaned_text = response_text.strip()
    # Remove markdown code blocks if present
    cleaned_text = re.sub(r'^```json\s*', '', cleaned_text)
    cleaned_text = re.sub(r'^```\s*', '', cleaned_text)
    cleaned_text = re.sub(r'\s*```$', '', cleaned_text)
    
    try:
        data = json.loads(cleaned_text)
    except json.JSONDecodeError as e:
        print(f"JSON Parse Error. Cleaned text: {cleaned_text}")
        raise ValueError(f"Invalid JSON returned from AI: {str(e)}")
        
    if isinstance(data, dict):
        for k, v in data.items():
            if isinstance(v, list):
                return v
    return data if isinstance(data, list) else []

def generate_flashcards(note_content: str = "", image_bytes_list: list[bytes] = None, difficulty: str = "medium", num_cards: int = 10) -> list:
    prompt = f"""
    You are an expert tutor. Create EXACTLY {num_cards} flashcards from the provided text or image.
    The difficulty level should be {difficulty}.
    Return a JSON array of objects. Each object must have a 'front' (the question or term) and a 'back' (the answer or definition).
    """
    if note_content:
        prompt += f"\nText:\n{note_content}"
        
    try:
        response_text = process_gemini_request(prompt, image_bytes_list)
        return extract_json_data(response_text)
    except Exception as e:
        print(f"Failed to generate flashcards: {str(e)}")
        raise ValueError(f"Failed to generate flashcards: {str(e)}")

def generate_quiz(note_content: str = "", image_bytes_list: list[bytes] = None, difficulty: str = "medium", num_cards: int = 5) -> list:
    prompt = f"""
    Create a multiple choice quiz with EXACTLY {num_cards} questions based on the provided text or image.
    The difficulty level should be {difficulty}.
    Return a JSON array of objects. Each object must have:
    - 'text': The question text
    - 'option_a': First option
    - 'option_b': Second option
    - 'option_c': Third option
    - 'option_d': Fourth option
    - 'correct_option': The correct option letter ('A', 'B', 'C', or 'D')
    - 'explanation': A short 1-2 sentence explanation of WHY the correct option is right.
    """
    if note_content:
        prompt += f"\nText:\n{note_content}"
        
    try:
        response_text = process_gemini_request(prompt, image_bytes_list)
        return extract_json_data(response_text)
    except Exception as e:
        print(f"Failed to generate quiz: {str(e)}")
        raise ValueError(f"Failed to generate quiz: {str(e)}")
