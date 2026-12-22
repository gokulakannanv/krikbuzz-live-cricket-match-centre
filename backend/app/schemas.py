from pydantic import BaseModel, EmailStr, Field

class Signup(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    name: str = Field(min_length=1, max_length=100)

class Login(BaseModel):
    email: EmailStr
    password: str

class PredictionIn(BaseModel):
    innings: int = Field(ge=1)
    over: int = Field(ge=0)
    bucket: str

class ChatIn(BaseModel):
    text: str = Field(min_length=1, max_length=500)

class AskIn(BaseModel):
    question: str = Field(min_length=1, max_length=500)
