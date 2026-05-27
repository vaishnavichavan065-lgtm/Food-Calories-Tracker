# config.py
import os
from dotenv import load_dotenv

basedir = os.path.abspath(os.path.dirname(__file__))

# Load environment variables from .env file located in the templates directory
env_path = os.path.join(basedir, 'templates', '.env')
load_dotenv(dotenv_path=env_path)

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'dev-secret-key-change-in-production'
    
    # SQLite Database Configuration
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or \
        'sqlite:///' + os.path.join(basedir, 'food_tracker.db')
    
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    JWT_SECRET_KEY = os.environ.get('JWT_SECRET_KEY') or 'jwt-secret-key-change-this'
    SPOONACULAR_API_KEY = os.environ.get('SPOONACULAR_API_KEY')
    
    GEMINI_API_KEY = os.environ.get('GEMINI_API_KEY')

    CLARIFAI_API_KEY = os.environ.get('CLARIFAI_API_KEY') or '82f6d4452fa847f48f8696fb0461f84d'