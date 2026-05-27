# auth.py
from flask import jsonify, request
from werkzeug.security import generate_password_hash, check_password_hash
from flask_jwt_extended import create_access_token, jwt_required, get_jwt_identity
from models import db, User
from datetime import timedelta

def register_user(data):
    """Register a new user"""
    if not data or not data.get('username') or not data.get('email') or not data.get('password'):
        return {'error': 'Missing required fields'}, 400
    
    if User.query.filter_by(username=data['username']).first():
        return {'error': 'Username already exists'}, 400
    
    if User.query.filter_by(email=data['email']).first():
        return {'error': 'Email already exists'}, 400
    
    hashed_password = generate_password_hash(data['password'])
    user = User(
        username=data['username'],
        email=data['email'],
        password=hashed_password
    )
    
    try:
        db.session.add(user)
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        return {'error': f'Database error: {str(e)}'}, 500
    
    return {'message': 'User created successfully', 'user_id': user.id}, 201

def login_user(data):
    """Login user"""
    if not data or not data.get('email') or not data.get('password'):
        return {'error': 'Email and password required'}, 400
    
    user = User.query.filter_by(email=data['email']).first()
    
    if not user or not check_password_hash(user.password, data['password']):
        return {'error': 'Invalid credentials'}, 401
    
    # Create JWT token
    access_token = create_access_token(
        identity=str(user.id),
        expires_delta=timedelta(days=7)
    )
    
    return {
        'message': 'Login successful',
        'access_token': access_token,
        'user': {
            'id': user.id,
            'username': user.username,
            'email': user.email,
            'profile_image': user.profile_image
        }
    }, 200