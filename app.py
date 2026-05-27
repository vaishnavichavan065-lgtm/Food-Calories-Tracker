from flask import Flask, render_template, request, jsonify
from flask_cors import CORS
from flask_jwt_extended import JWTManager, jwt_required, get_jwt_identity, create_access_token, get_jwt, verify_jwt_in_request
from models import db, User, FoodLog, DietPlan, Meal, MealItem, WaterLog, AdminSettings, Food, SearchQuery, UserSearch
from config import Config
from auth import register_user, login_user
import os
from datetime import datetime, timedelta, date
from werkzeug.exceptions import HTTPException
from werkzeug.security import generate_password_hash
from werkzeug.utils import secure_filename
import json
import base64
import urllib.request
import urllib.error
import urllib.parse
from sqlalchemy import text, inspect, func
import google.generativeai as genai
import re
import requests

app = Flask(__name__, static_folder='static', template_folder='templates')

# Load configuration from config.py
app.config.from_object(Config)

# Initialize extensions
db.init_app(app)
jwt = JWTManager(app)
CORS(app)

# Create tables and handle migrations
with app.app_context():
    db.create_all()
    
    # Check and migrate food_log table if needed
    inspector = inspect(db.engine)
    if 'food_log' in inspector.get_table_names():
        columns = [c['name'] for c in inspector.get_columns('food_log')]
        
        with db.engine.connect() as conn:
            if 'meal_type' not in columns:
                conn.execute(text("ALTER TABLE food_log ADD COLUMN meal_type VARCHAR(20) DEFAULT 'Snacks'"))
            
            if 'status' not in columns:
                conn.execute(text("ALTER TABLE food_log ADD COLUMN status VARCHAR(20) DEFAULT 'consumed'"))
                
            if 'quantity' not in columns:
                conn.execute(text("ALTER TABLE food_log ADD COLUMN quantity VARCHAR(50) DEFAULT '1 serving'"))
            
            if 'image_url' not in columns:
                conn.execute(text("ALTER TABLE food_log ADD COLUMN image_url VARCHAR(500)"))
            
            conn.commit()
            
    # Check and migrate user table for profile_image
    if 'user' in inspector.get_table_names():
        columns = [c['name'] for c in inspector.get_columns('user')]
        with db.engine.connect() as conn:
            if 'profile_image' not in columns:
                conn.execute(text("ALTER TABLE user ADD COLUMN profile_image TEXT"))
            conn.commit()
            
    # Check and migrate diet_plan table for goal
    if 'diet_plan' in inspector.get_table_names():
        columns = [c['name'] for c in inspector.get_columns('diet_plan')]
        with db.engine.connect() as conn:
            if 'goal' not in columns:
                conn.execute(text("ALTER TABLE diet_plan ADD COLUMN goal VARCHAR(50)"))
            conn.commit()
            
    # Check and migrate diet_plan table for date
    if 'diet_plan' in inspector.get_table_names():
        columns = [c['name'] for c in inspector.get_columns('diet_plan')]
        with db.engine.connect() as conn:
            if 'date' not in columns:
                conn.execute(text("ALTER TABLE diet_plan ADD COLUMN date DATE"))
            conn.commit()

    # Check and migrate meal_item table for image_url
    if 'meal_item' in inspector.get_table_names():
        columns = [c['name'] for c in inspector.get_columns('meal_item')]
        with db.engine.connect() as conn:
            if 'image_url' not in columns:
                conn.execute(text("ALTER TABLE meal_item ADD COLUMN image_url VARCHAR(500)"))
            conn.commit()

    # Check and migrate user table for is_active
    if 'user' in inspector.get_table_names():
        columns = [c['name'] for c in inspector.get_columns('user')]
        with db.engine.connect() as conn:
            if 'is_active' not in columns:
                conn.execute(text("ALTER TABLE user ADD COLUMN is_active BOOLEAN DEFAULT TRUE"))
            conn.commit()

    # Populate Food table from mock data if it's empty
    if 'food' in inspector.get_table_names():
        # Always sync mock data to ensure updates are reflected
        print("Syncing Food table with mock data...")
        from templates.mock_foods import MOCK_FOOD_CATEGORIES

        def safe_float(value):
            if value is None: return 0.0
            s_val = str(value).lower().replace('g', '').strip()
            try:
                return float(s_val)
            except (ValueError, TypeError):
                return 0.0

        for category, foods in MOCK_FOOD_CATEGORIES.items():
            for food_data in foods:
                existing_food = Food.query.filter_by(name=food_data['name']).first()
                
                if existing_food:
                    # Update existing food
                    existing_food.calories = safe_float(food_data['calories'])
                    existing_food.protein = safe_float(food_data.get('protein'))
                    existing_food.carbs = safe_float(food_data.get('carbs'))
                    existing_food.fat = safe_float(food_data.get('fat'))
                    existing_food.category = category
                    if food_data.get('image'):
                        existing_food.image = food_data.get('image')
                else:
                    # Insert new food
                    new_food = Food(
                        name=food_data['name'],
                        category=category,
                        calories=safe_float(food_data['calories']),
                        protein=safe_float(food_data.get('protein')),
                        carbs=safe_float(food_data.get('carbs')),
                        fat=safe_float(food_data.get('fat')),
                        image=food_data.get('image')
                    )
                    db.session.add(new_food)
        db.session.commit()
        print("Food table synced.")

# --- Page Routes ---
@app.route('/')
@app.route('/index.html')
def index():
    return render_template('index.html')

@app.route('/login.html')
def login_page():
    return render_template('login.html')

@app.route('/signup.html')
def signup_page():
    return render_template('signup.html')

@app.route('/forgot-password')
def forgot_password_page():
    return render_template('forgot_password.html')

@app.route('/dashboard.html')
@app.route('/dashboard')
def dashboard():
    return render_template('dashboard.html')

@app.route('/create-plan.html')
@app.route('/create-plan')
def create_plan():
    return render_template('create-plan.html')

@app.route('/track-progress.html')
@app.route('/track-progress')
def track_progress():
    return render_template('track-progress.html')

@app.route('/profile.html')
@app.route('/profile')
def profile():
    return render_template('profile.html')

@app.route('/admin/login')
def admin_login_page():
    return render_template('admin_login.html')

@app.route('/admin/dashboard')
def admin_dashboard_page():
    return render_template('admin_dashboard.html')

@app.route('/admin/settings')
def admin_settings_page():
    return render_template('admin_settings.html')

@app.route('/admin/food')
def admin_food_page():
    return render_template('admin_food.html')

# --- API Routes ---

@app.route('/api/register', methods=['POST'])
def register():
    try:
        data = request.get_json()
        response, status = register_user(data)
        return jsonify(response), status
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/login', methods=['POST'])
def login():
    try:
        data = request.get_json()
        user = User.query.filter_by(email=data.get('email')).first()
        if user and not user.is_active:
            return jsonify({'error': 'This account has been disabled by an administrator.'}), 403

        response, status = login_user(data)
        return jsonify(response), status
    except Exception as e:
        print(f"Error in login route: {e}")
        return jsonify({"error": str(e)}), 500

@app.route('/api/forgot-password', methods=['POST'])
def api_forgot_password():
    data = request.get_json()
    email = data.get('email')
    password = data.get('password')
    
    if not email or not password:
        return jsonify({'error': 'Email and new password are required.'}), 400

    user = User.query.filter_by(email=email).first()
    if not user:
        return jsonify({'error': 'Email not found.'}), 404
        
    user.password = generate_password_hash(password)
    db.session.commit()
    
    return jsonify({'success': True, 'message': 'Password reset successfully.'})

def fetch_spoonacular_image(query, api_key):
    """Helper to fetch food image from Spoonacular"""
    try:
        encoded_query = urllib.parse.quote(query)
        # Prioritize natural dish images by searching for recipes
        url = f"https://api.spoonacular.com/recipes/complexSearch?query={encoded_query}&number=1&addRecipeInformation=true&type=main+course,side+dish,appetizer,salad,bread,breakfast,soup,beverage,sauce,dessert&apiKey={api_key}"
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req) as response:
            if response.getcode() == 200:
                data = json.loads(response.read().decode('utf-8'))
                if data.get('results') and len(data['results']) > 0:
                    return data['results'][0].get('image')
    except Exception as e:
        print(f"Spoonacular Image Fetch Error: {e}")
    return None

def fetch_themealdb_image(query):
    """Helper to fetch food image from TheMealDB, which specializes in dish images."""
    try:
        # Sanitize query for better API results (e.g., "Poha (100g)" -> "Poha")
        clean_query = query.split('(')[0].strip()
        encoded_query = urllib.parse.quote(clean_query)
        url = f"https://www.themealdb.com/api/json/v1/1/search.php?s={encoded_query}"
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req) as response:
            if response.getcode() == 200:
                data = json.loads(response.read().decode('utf-8'))
                if data.get('meals'):
                    # Find the best match if multiple meals are returned
                    for meal in data['meals']:
                        if clean_query.lower() in meal['strMeal'].lower():
                            return meal.get('strMealThumb')
                    return data['meals'][0].get('strMealThumb') # Fallback to first result
    except Exception as e:
        print(f"TheMealDB Image Fetch Error: {e}")
    return None

def fetch_food_image(query, spoon_key):
    """
    Fetches a food image from various APIs, prioritizing real dish images.
    Priority: 1. TheMealDB (dishes), 2. Spoonacular (recipes/ingredients)
    """
    # 1. Try TheMealDB first as it often has better "real dish" images
    image_url = fetch_themealdb_image(query)
    if image_url:
        return image_url
        
    # 2. Fallback to Spoonacular if TheMealDB fails or returns nothing
    return fetch_spoonacular_image(query, spoon_key)

@app.route('/api/search-food', methods=['GET'])
def search_food():
    query = request.args.get('q', '').lower().strip()
    if not query:
        return jsonify({"foods": []})

    # Log search query for analytics
    try:
        search_log = SearchQuery.query.filter_by(term=query).first()
        if search_log:
            search_log.count += 1
        else:
            search_log = SearchQuery(term=query)
            db.session.add(search_log)
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        print(f"Error logging search query: {e}")

    # Log user-specific search history if authenticated
    try:
        if verify_jwt_in_request(optional=True):
            user_id = get_jwt_identity()
            if user_id:
                new_search = UserSearch(user_id=int(user_id), term=query)
                db.session.add(new_search)
                db.session.commit()
    except Exception as e:
        db.session.rollback()
        print(f"Error logging user search history: {e}")

    # 1. Search local DB (Priority)
    results = []
    local_foods = Food.query.filter(Food.name.ilike(f'%{query}%')).limit(10).all()
    
    spoon_key = app.config.get('SPOONACULAR_API_KEY')
    images_updated = False

    for food in local_foods:
        # Dynamic Image Fetching: If local food has no image, try to fetch it
        if not food.image and spoon_key:
            try:
                img_url = fetch_food_image(food.name, spoon_key)
                if img_url:
                    food.image = img_url
                    images_updated = True
            except Exception as e:
                print(f"Error fetching dynamic image for {food.name}: {e}")

        results.append({
            "name": food.name, "calories": food.calories, "protein": food.protein,
            "carbs": food.carbs, "fat": food.fat, "image": food.image,
            "is_local": True
        })
    
    if images_updated:
        try:
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            print(f"Error saving fetched images: {e}")
    
    # If local results are found, return them immediately.
    if results:
        return jsonify({"foods": results})

    # 2. External API - Fetch and combine with local DB results
    if query:
        # Track existing names to prevent duplicates
        existing_names = {item['name'].lower() for item in results} # This will be empty, but good practice

        # 1. Try Spoonacular API
        try:
            spoon_key = app.config.get('SPOONACULAR_API_KEY')
            encoded_query = urllib.parse.quote(query)
            # Use complexSearch to get image as well, but guessNutrition is better for macros.
            # We'll call guessNutrition for macros, and if we need an image, we might need a separate call or use a fallback.
            # Actually, let's try to get image separately if guessNutrition doesn't provide it (it usually doesn't).
            
            url = f"https://api.spoonacular.com/recipes/guessNutrition?title={encoded_query}&apiKey={spoon_key}"
            
            headers = {'User-Agent': 'Mozilla/5.0'}
            req = urllib.request.Request(url, headers=headers)
            
            with urllib.request.urlopen(req) as response:
                if response.getcode() == 200:
                    data = json.loads(response.read().decode('utf-8'))
                    if 'calories' in data:
                        val = lambda k: data.get(k, {}).get('value', 0)
                        
                        # Only add if not already in results
                        if query.lower() not in existing_names:
                            results.append({
                                "name": query.title(), 
                                "calories": val('calories'), 
                                "protein": val('protein'), 
                                "carbs": val('carbs'), 
                                "fat": val('fat'),
                                "image": None,
                                "is_local": False
                            })
                            existing_names.add(query.lower())
        except Exception as e:
            print(f"Spoonacular Search Error: {e}")

        # 3. OpenFoodFacts (Augment if few results or specific match wanted)
        # Only fetch if we have fewer than 10 results to avoid overwhelming the user/API
        if len(results) < 10:
            try:
                encoded_query = urllib.parse.quote(query)
                url = f"https://world.openfoodfacts.org/cgi/search.pl?search_terms={encoded_query}&search_simple=1&action=process&json=1"
                headers = {'User-Agent': 'FoodTracker/1.0'}
                req = urllib.request.Request(url, headers=headers)
                
                with urllib.request.urlopen(req) as response:
                    if response.getcode() == 200:
                        data = json.loads(response.read().decode('utf-8'))
                        products = data.get('products', [])
                        for p in products[:5]:
                            nutriments = p.get('nutriments', {})
                            # Try English name first, then fallback to local name
                            name = p.get('product_name_en') or p.get('product_name', 'Unknown')
                            if not name: continue
                            
                            cal = nutriments.get('energy-kcal_100g', 0)
                            if cal:
                                food_name = f"{name} (100g)"
                                if food_name.lower() not in existing_names:
                                    results.append({
                                        "name": food_name,
                                        "calories": int(cal),
                                        "protein": float(nutriments.get('proteins_100g', 0)),
                                        "carbs": float(nutriments.get('carbohydrates_100g', 0)),
                                        "fat": float(nutriments.get('fat_100g', 0)),
                                        # Avoid packaged product images from OpenFoodFacts
                                        "image": None,
                                        "is_local": False
                                    })
                                    existing_names.add(food_name.lower())
            except Exception as e:
                print(f"OpenFoodFacts Search Error: {e}")
            
    return jsonify({"foods": results})

def detect_food_with_gemini(base64_image, api_key, mimetype='image/jpeg'):
    """Helper function to detect food using Google Gemini Vision as a fallback."""
    if not api_key:
        print("Gemini API Key not configured. Cannot use as fallback.")
        return None, "Gemini API Key not configured"
    
    try:
        genai.configure(api_key=api_key)
        
        # Convert Base64 string back to bytes for the Gemini SDK
        image_bytes = base64.b64decode(base64_image)
        image_parts = [{"mime_type": mimetype, "data": image_bytes}]
        
        prompt = "Analyze the image and identify the most prominent food item. Respond with only the name of the food (e.g., 'Pizza', 'Samosa', 'Chicken Biryani'). If no food is clearly visible, respond with 'No food detected'."
        
        # Add safety settings to prevent false positives on blocking
        safety_settings = [
            {"category": "HARM_CATEGORY_HARASSMENT", "threshold": "BLOCK_NONE"},
            {"category": "HARM_CATEGORY_HATE_SPEECH", "threshold": "BLOCK_NONE"},
            {"category": "HARM_CATEGORY_SEXUALLY_EXPLICIT", "threshold": "BLOCK_NONE"},
            {"category": "HARM_CATEGORY_DANGEROUS_CONTENT", "threshold": "BLOCK_NONE"}
        ]
        
        # Try specific model versions if the alias fails
        candidate_models = [
            'gemini-2.5-flash',
            'gemini-2.5-pro',
            'gemini-2.0-flash',
            'gemini-flash-latest',
            'gemini-1.5-flash',
            'gemini-pro-vision'
        ]
        food_name = None
        errors = []

        for model_name in candidate_models:
            try:
                print(f"Attempting to use Gemini model: {model_name}")
                model = genai.GenerativeModel(model_name)
                response = model.generate_content([prompt, image_parts[0]], safety_settings=safety_settings)
                # Check text access (throws if blocked)
                food_name = re.sub(r'[\*\n]', '', response.text).strip()
                print(f"Success with model: {model_name}")
                break
            except Exception as e:
                print(f"Failed with {model_name}: {str(e)}")
                errors.append(f"{model_name}: {str(e)}")
        
        if not food_name:
            # Check the actual installed version to verify if update worked
            try:
                lib_ver = genai.__version__
            except:
                lib_ver = "unknown"
            
            # Try to list available models to help debugging
            try:
                available = [m.name for m in genai.list_models()]
                avail_str = ", ".join(available)
            except:
                avail_str = "Could not fetch list"
                
            error_msg = f"Gemini Failed (Lib: {lib_ver}). Available: [{avail_str}]. Errors: " + " | ".join(errors)
            return None, error_msg
        
        if "no food detected" in food_name.lower():
            print("Gemini Vision: No food detected in image.")
            return None, "No food was detected in the image."

        return food_name, None

    except Exception as e:
        error_str = str(e)
        # Provide a specific hint if the outdated library error is detected
        if "v1beta" in error_str and "not found" in error_str:
            error_str = f"{error_str} --- HINT: Your library is outdated. Stop the server and run: pip install --upgrade google-generativeai"
        print(f"Gemini Vision API Error: {error_str}")
        return None, error_str

@app.route('/api/scan-food', methods=['POST'])
def scan_food():
    if 'image' not in request.files:
        return jsonify({'success': False, 'error': 'No image uploaded'}), 400
    
    file = request.files['image']
    
    if file.filename == '':
        return jsonify({'success': False, 'error': 'No selected file'}), 400

    try:
        # Get mimetype from the uploaded file
        mimetype = file.mimetype

        # 1. Detect Food Name using Clarifai API
        api_key = app.config.get('CLARIFAI_API_KEY')
        
        if not api_key:
            return jsonify({'success': False, 'error': 'Clarifai API Key not configured.'}), 500

        # Save the uploaded image temporarily on the server
        upload_folder = os.path.join(app.root_path, 'static', 'uploads')
        os.makedirs(upload_folder, exist_ok=True)
        
        filename = secure_filename(file.filename)
        filepath = os.path.join(upload_folder, filename)
        file.save(filepath)

        # Convert the uploaded image into Base64 format from the saved file
        with open(filepath, "rb") as image_file:
            base64_image = base64.b64encode(image_file.read()).decode('utf-8')
        
        headers = {
            'Authorization': f'Key {api_key}',
            'Content-Type': 'application/json'
        }
        
        payload = {
            "inputs": [{"data": {"image": {"base64": base64_image}}}]
        }
        
        # Send image to Clarifai Food Model
        # Use explicit Model ID 'bd367be194cf45149e75f01d59f77ba7' (General Food) to ensure correct routing
        api_url = "https://api.clarifai.com/v2/users/clarifai/apps/main/models/food-item-recognition/outputs"
        
        food_name = None
        clarifai_failed = False
        clarifai_error_payload = ({'success': False, 'error': 'An unknown AI error occurred.'}, 500)
        
        try:
            response = requests.post(api_url, headers=headers, json=payload)
            
            if response.status_code == 200:
                result = response.json()
                if 'outputs' in result and len(result['outputs']) > 0:
                    output = result['outputs'][0]
                    if 'data' in output and 'concepts' in output['data']:
                        concepts = output['data']['concepts']
                        
                        # 1. Define Blocklist for Non-Food/Generic Items to improve accuracy
                        IGNORED_LABELS = {
                            'food', 'dish', 'meal', 'cuisine', 'ingredient', 'nutrition', 'recipe',
                            'tasty', 'delicious', 'yummy', 'healthy', 'lunch', 'dinner', 'breakfast',
                            'snack', 'appetizer', 'dessert', 'beverage', 'drink', 'plate', 'bowl',
                            'platter', 'cutlery', 'spoon', 'fork', 'knife', 'table', 'tableware',
                            'container', 'served', 'presentation', 'garnish', 'vegetable', 'fruit',
                            'meat', 'dairy', 'produce', 'natural foods', 'local food', 'vegan nutrition',
                            'vegetarian food', 'fast food', 'junk food', 'comfort food', 'finger food',
                            'street food', 'still life', 'no person', 'indoors', 'restaurant', 'dining',
                            'eating', 'people', 'man', 'woman', 'child', 'leaf vegetable', 'root vegetable',
                            'cruciferous vegetables', 'fruit and vegetables', 'herbs', 'condiment',
                            'dairy product', 'staple food', 'baked goods', 'curry', 'stew', 'soup', 'gravy'
                        }
                        
                        # 2. Filter concepts to find the most specific food item
                        # Get potential candidates that are NOT in the ignored list
                        valid_concepts = [
                            c for c in concepts 
                            if c['name'].lower() not in IGNORED_LABELS and c['value'] > 0.0
                        ]
                        
                        if valid_concepts:
                            # Pick the top valid concept (most likely specific food)
                            food_name = valid_concepts[0]['name']
                        elif concepts:
                            # Fallback to the top concept if everything was filtered (unlikely, but safe)
                            food_name = concepts[0]['name']
            else:
                # Clarifai failed, set flag to try Gemini
                print(f"Clarifai API Error ({response.status_code}): {response.text}")
                clarifai_failed = True
                clarifai_error_payload = ({'success': False, 'error': f'AI Error ({response.status_code}): Please check API Key.'}, response.status_code)

        except requests.exceptions.RequestException as e:
            print(f"Clarifai Connection Failed: {e}")
            clarifai_failed = True
            clarifai_error_payload = ({'success': False, 'error': f'Connection Error: {str(e)}'}, 500)

        # If Clarifai failed, attempt fallback to Gemini
        if clarifai_failed:
            print("Attempting fallback to Gemini Vision...")
            gemini_key = app.config.get('GEMINI_API_KEY')
            # Pass the mimetype to the Gemini function
            food_name, gemini_error = detect_food_with_gemini(base64_image, gemini_key, mimetype)
            
            # If Gemini also fails, then return the original Clarifai error
            # Or update error if Gemini key was present but failed
            if not food_name and gemini_key:
                 # Show the specific error from Gemini to help debugging
                 clarifai_error_payload = ({'success': False, 'error': f'Gemini AI Error: {gemini_error}'}, 500)
            
            if not food_name:
                return jsonify(clarifai_error_payload[0]), clarifai_error_payload[1]
            
        # 2. Fetch Nutrition for detected food (using existing system logic)
        food_data = None
        
        # A. Check Local DB first (Priority)
        local_food = Food.query.filter(Food.name.ilike(f'%{food_name}%')).first()
        if local_food:
            food_data = {
                "name": local_food.name, "calories": local_food.calories, "protein": local_food.protein,
                "carbs": local_food.carbs, "fat": local_food.fat, "image": local_food.image,
                "is_local": True
            }
            
        # B. Check Spoonacular if not in local DB (Fallback)
        spoon_key = app.config.get('SPOONACULAR_API_KEY')
        if not food_data and spoon_key:
            try:
                encoded_query = urllib.parse.quote(food_name)
                nutri_url = f"https://api.spoonacular.com/recipes/guessNutrition?title={encoded_query}&apiKey={spoon_key}"
                req = urllib.request.Request(nutri_url, headers={'User-Agent': 'Mozilla/5.0'})
                
                with urllib.request.urlopen(req) as resp:
                    if resp.getcode() == 200:
                        ndata = json.loads(resp.read().decode('utf-8'))
                        val = lambda k: ndata.get(k, {}).get('value', 0)
                        
                        if val('calories'):
                            food_data = {
                                "name": food_name.title(), "calories": int(val('calories')), 
                                "protein": float(val('protein')), "carbs": float(val('carbs')), 
                                "fat": float(val('fat')), "image": None,
                                "is_local": False
                            }
            except Exception as e:
                print(f"Spoonacular nutrition fetch error: {e}")
        
        # C. Check OpenFoodFacts (Fallback if Spoonacular failed or no key)
        if not food_data:
            try:
                encoded_query = urllib.parse.quote(food_name)
                off_url = f"https://world.openfoodfacts.org/cgi/search.pl?search_terms={encoded_query}&search_simple=1&action=process&json=1"
                req = urllib.request.Request(off_url, headers={'User-Agent': 'FoodTracker/1.0'})
                with urllib.request.urlopen(req) as response:
                     if response.getcode() == 200:
                        data = json.loads(response.read().decode('utf-8'))
                        products = data.get('products', [])
                        if products:
                            p = products[0]
                            nutriments = p.get('nutriments', {})
                            cal = nutriments.get('energy-kcal_100g', 0)
                            if cal:
                                food_data = {
                                    "name": food_name.title(),
                                    "calories": int(cal),
                                    "protein": float(nutriments.get('proteins_100g', 0)),
                                    "carbs": float(nutriments.get('carbohydrates_100g', 0)),
                                    "fat": float(nutriments.get('fat_100g', 0)),
                                    "image": None,
                                    "is_local": False
                                }
            except Exception as e:
                print(f"OpenFoodFacts fallback error: {e}")

        # Fallback if nutrition not found
        if not food_data:
            food_data = {
                "name": food_name.title(), "calories": 0, "protein": 0, "carbs": 0, "fat": 0, "image": None,
                "is_local": False
            }
            
        # 3. Set the image to the uploaded image URL so the user sees what they scanned
        # This overrides any generic image found in the DB
        food_data['image'] = f"/static/uploads/{filename}"
            
        return jsonify({'success': True, 'food': food_data})

    except Exception as e:
        print(f"Scan Food Error: {e}")
        return jsonify({'success': False, 'error': f'Failed to analyze image: {str(e)}'}), 500

@app.route('/api/add-food', methods=['POST'])
@jwt_required()
def add_food():
    current_user_id = int(get_jwt_identity())
    data = request.get_json()
    
    if not data or 'food_name' not in data or 'calories' not in data:
        return jsonify({'success': False, 'error': 'Missing data'}), 400
        
    meal_type = data.get('meal_type', 'Snacks')

    new_log = FoodLog(
        user_id=current_user_id, 
        food_name=data['food_name'], 
        calories=data['calories'],
        meal_type=meal_type,
        status=data.get('status', 'consumed'),
        quantity=data.get('quantity', '1 serving'),
        image_url=data.get('image_url')
    )
    db.session.add(new_log)
    
    # Sync with Diet Plan: Add this food to the plan if it's not already there
    plan = DietPlan.query.filter_by(user_id=current_user_id).first()
    if not plan:
        plan = DietPlan(user_id=current_user_id, name="My Daily Log Plan", goal="General")
        db.session.add(plan)
        db.session.flush()

    # Find or create the meal section (e.g., Breakfast) in the plan
    meal = Meal.query.filter_by(diet_plan_id=plan.id, meal_type=meal_type).first()
    if not meal:
        meal = Meal(diet_plan_id=plan.id, meal_type=meal_type)
        db.session.add(meal)
        db.session.flush()
        
    # Check if item already exists in the plan to avoid duplicates
    existing_item = MealItem.query.filter_by(meal_id=meal.id, food_name=data['food_name']).first()
    
    if not existing_item:
        new_plan_item = MealItem(
            meal_id=meal.id, 
            food_name=data['food_name'], 
            calories=data['calories'], 
            quantity=data.get('quantity', '1 serving'),
            image_url=data.get('image_url')
        )
        db.session.add(new_plan_item)
            
    db.session.commit()
    return jsonify({'success': True, 'message': 'Food added successfully'})

@app.route('/api/save-plan', methods=['POST'])
@jwt_required()
def save_plan():
    current_user_id = int(get_jwt_identity())
    data = request.get_json()
    
    # Handle Date: Default to today if not provided
    plan_date_str = data.get('date')
    if plan_date_str:
        try:
            plan_date = datetime.strptime(plan_date_str, '%Y-%m-%d').date()
        except:
            plan_date = datetime.utcnow().date()
    else:
        plan_date = datetime.utcnow().date()

    # Check for existing plan for THIS date
    existing_plan = DietPlan.query.filter_by(user_id=current_user_id, date=plan_date).first()
    
    if existing_plan:
        # --- Sync with Food Log: Remove logs for items being removed from the plan ---
        old_items = set()
        for meal in existing_plan.meals:
            for item in meal.items:
                old_items.add((meal.meal_type, item.food_name))
        
        new_items = set()
        for m_data in data.get('meals', []):
            m_type = m_data['type']
            for item in m_data.get('items', []):
                new_items.add((m_type, item['name']))
        
        removed_items = old_items - new_items
        
        if removed_items:
            today = datetime.utcnow().date()
            start_of_day = datetime.combine(today, datetime.min.time())
            # Find logs for today that match removed items
            logs_to_delete = FoodLog.query.filter(FoodLog.user_id == current_user_id, FoodLog.date >= start_of_day).all()
            for log in logs_to_delete:
                if (log.meal_type, log.food_name) in removed_items:
                    db.session.delete(log)

        db.session.delete(existing_plan)
        db.session.flush() # Ensure delete is processed before adding new
    
    new_plan = DietPlan(
        user_id=current_user_id, 
        name=data.get('name', 'My Diet Plan'), 
        goal=data.get('goal'),
        date=plan_date
    )
    db.session.add(new_plan)
    db.session.flush()
    
    meals_data = data.get('meals', [])
    for m_data in meals_data:
        meal = Meal(diet_plan_id=new_plan.id, meal_type=m_data['type'])
        db.session.add(meal)
        db.session.flush()
        
        for item in m_data.get('items', []):
            meal_item = MealItem(
                meal_id=meal.id,
                food_name=item['name'],
                calories=int(item['calories']),
                quantity=item.get('quantity', '1 serving'),
                image_url=item.get('image')
            )
            db.session.add(meal_item)
            
    db.session.commit()
    return jsonify({'success': True, 'message': 'Plan saved successfully'})

@app.route('/api/get-plan', methods=['GET'])
@jwt_required()
def get_plan():
    current_user_id = int(get_jwt_identity())
    
    date_str = request.args.get('date')
    if date_str:
        try:
            query_date = datetime.strptime(date_str, '%Y-%m-%d').date()
            plan = DietPlan.query.filter_by(user_id=current_user_id, date=query_date).first()
        except:
             return jsonify({'success': False, 'message': 'Invalid date format'})
    else:
        # Default to today
        today = datetime.utcnow().date()
        plan = DietPlan.query.filter_by(user_id=current_user_id, date=today).first()
    
    if not plan:
        return jsonify({'success': False, 'message': 'No plan found', 'date': date_str or datetime.utcnow().strftime('%Y-%m-%d')})
        
    plan_data = {
        'id': plan.id,
        'name': plan.name,
        'date': plan.date.strftime('%Y-%m-%d') if plan.date else None,
        'meals': []
    }
    
    for meal in plan.meals:
        items = []
        total_cals = 0
        for item in meal.items:
            items.append({
                'id': item.id,
                'name': item.food_name,
                'calories': item.calories,
                'quantity': item.quantity,
                'image': item.image_url
            })
            total_cals += item.calories
            
        plan_data['meals'].append({
            'type': meal.meal_type,
            'items': items,
            'total_calories': total_cals
        })
        
    return jsonify({'success': True, 'plan': plan_data})

@app.route('/api/delete-plan', methods=['DELETE'])
@jwt_required()
def delete_plan():
    current_user_id = int(get_jwt_identity())
    try:
        # Use fetch + delete to trigger SQLAlchemy cascade
        plan = DietPlan.query.filter_by(user_id=current_user_id).first()
        if plan:
            db.session.delete(plan)
        db.session.commit()
        return jsonify({'success': True, 'message': 'Plan deleted successfully'})
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/api/search-history', methods=['GET'])
@jwt_required()
def get_search_history():
    current_user_id = int(get_jwt_identity())
    searches = UserSearch.query.filter_by(user_id=current_user_id).order_by(UserSearch.date.desc()).limit(20).all()
    
    search_list = [{
        'term': s.term,
        'date': s.date.strftime('%d %b, %H:%M')
    } for s in searches]
    
    return jsonify({'success': True, 'searches': search_list})

@app.route('/api/estimate-calories', methods=['POST'])
@jwt_required()
def estimate_calories():
    data = request.get_json()
    food_name = data.get('food_name', '')

    if not food_name:
        return jsonify({'error': 'Food name required'}), 400

    query = food_name.lower()
    calories = 0
    image_url = None

    # 1. Check local DB first (Priority)
    food_item = Food.query.filter(Food.name.ilike(f'%{query}%')).first()
    if food_item:
        calories = food_item.calories
        image_url = food_item.image

    # 2. If not found locally, try Spoonacular API (Fallback)
    if not calories:
        try:
            spoon_key = app.config.get('SPOONACULAR_API_KEY')
            encoded_query = urllib.parse.quote(query)
            url = f"https://api.spoonacular.com/recipes/guessNutrition?title={encoded_query}&apiKey={spoon_key}"
            
            headers = {'User-Agent': 'Mozilla/5.0'}
            req = urllib.request.Request(url, headers=headers)
            
            with urllib.request.urlopen(req) as response:
                if response.getcode() == 200:
                    api_data = json.loads(response.read().decode('utf-8'))
                    cal_value = api_data.get('calories', {}).get('value')
                    if cal_value is not None:
                        calories = int(cal_value)
            
            # Fetch image
            image_url = fetch_food_image(query, spoon_key)
        except Exception as e:
            print(f"Spoonacular API Error in calorie estimation: {e}")

    # 3. Fallback to OpenFoodFacts if still no result
    if not calories:
        try:
            encoded_query = urllib.parse.quote(query)
            url = f"https://world.openfoodfacts.org/cgi/search.pl?search_terms={encoded_query}&search_simple=1&action=process&json=1"
            headers = {'User-Agent': 'FoodTracker/1.0'}
            req = urllib.request.Request(url, headers=headers)
            
            with urllib.request.urlopen(req) as response:
                if response.getcode() == 200:
                    api_data = json.loads(response.read().decode('utf-8'))
                    products = api_data.get('products', [])
                    if products:
                        nutriments = products[0].get('nutriments', {})
                        cal_value = nutriments.get('energy-kcal_100g')
                        if cal_value is not None:
                            calories = int(cal_value)
                        image_url = products[0].get('image_url')
        except Exception as e:
            print(f"OpenFoodFacts API Error in calorie estimation: {e}")

    return jsonify({'name': food_name, 'calories': calories, 'image': image_url})

@app.route('/api/logs', methods=['GET'])
@jwt_required()
def get_logs():
    current_user_id = int(get_jwt_identity())
    
    # Handle Date Parameter
    date_str = request.args.get('date')
    if date_str:
        try:
            query_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        except ValueError:
            return jsonify({'error': 'Invalid date format'}), 400
    else:
        query_date = datetime.utcnow().date()

    start_of_day = datetime.combine(query_date, datetime.min.time())
    end_of_day = datetime.combine(query_date, datetime.max.time())
    
    # Get logs for specific date
    today_logs_query = FoodLog.query.filter(
        FoodLog.user_id == current_user_id,
        FoodLog.date >= start_of_day,
        FoodLog.date <= end_of_day
    ).order_by(FoodLog.date.desc()).all()
    
    daily_logs = []
    # Correctly calculate total calories by summing only 'consumed' items
    total_calories = sum(log.calories for log in today_logs_query if log.status == 'consumed')
    
    for log in today_logs_query:
        daily_logs.append({
            'id': log.id, 'food_name': log.food_name, 'calories': log.calories,
            'date': log.date.strftime('%H:%M'), 'meal_type': log.meal_type or 'Snacks',
            'status': log.status or 'consumed', 'quantity': log.quantity or '1 serving',
            'image': log.image_url
        })
            
    return jsonify({'logs': daily_logs, 'total_calories': total_calories, 'goal': 2000})

@app.route('/api/update-log/<int:log_id>', methods=['PUT'])
@jwt_required()
def update_log(log_id):
    current_user_id = int(get_jwt_identity())
    data = request.get_json()
    
    log = FoodLog.query.get(log_id)
    if not log or log.user_id != current_user_id:
        return jsonify({'error': 'Log not found or unauthorized'}), 404
        
    if 'status' in data:
        log.status = data['status']
        # If skipped, effectively 0 calories for totals, but we keep the original value in DB or handle in frontend?
        # Let's keep original calories in DB but frontend/stats will treat skipped as 0.
    if 'quantity' in data:
        log.quantity = data['quantity']
    if 'calories' in data:
        log.calories = int(data['calories'])
    if 'food_name' in data:
        log.food_name = data['food_name']
        
    db.session.commit()
    return jsonify({'success': True, 'message': 'Log updated'})

@app.route('/api/calories-history', methods=['GET'])
@jwt_required()
def get_calories_history():
    current_user_id = int(get_jwt_identity())
    
    # Calculate date range (Last 7 days)
    today = datetime.utcnow().date()
    start_date = today - timedelta(days=6)
    
    logs = FoodLog.query.filter(
        FoodLog.user_id == current_user_id,
        FoodLog.date >= datetime.combine(start_date, datetime.min.time())
    ).all()
    
    # Initialize dictionary for last 7 days with 0
    history = { (start_date + timedelta(days=i)).strftime('%a'): 0 for i in range(7) }
    
    for log in logs:
        day_label = log.date.strftime('%a')
        if day_label in history:
            history[day_label] += log.calories
            
    return jsonify(history)

@app.route('/api/delete-food/<int:log_id>', methods=['DELETE'])
@jwt_required()
def delete_food(log_id):
    current_user_id = int(get_jwt_identity())
    log = FoodLog.query.get(log_id)
    
    if not log or log.user_id != current_user_id:
        return jsonify({'error': 'Log not found or unauthorized'}), 404
        
    # Sync with Diet Plan: Delete the corresponding item from the plan
    plan = DietPlan.query.filter_by(user_id=current_user_id).first()
    
    if plan:
        meal = Meal.query.filter_by(diet_plan_id=plan.id, meal_type=log.meal_type).first()
        if meal:
            # Find item by name to remove it from the plan
            item_to_delete = MealItem.query.filter_by(meal_id=meal.id, food_name=log.food_name).first()
            if item_to_delete:
                db.session.delete(item_to_delete)
        
    db.session.delete(log)
    db.session.commit()
    return jsonify({'success': True, 'message': 'Food log and plan item deleted'})

@app.route('/api/delete-plan-item/<int:item_id>', methods=['DELETE'])
@jwt_required()
def delete_plan_item(item_id):
    current_user_id = int(get_jwt_identity())
    item = MealItem.query.get(item_id)
    if not item:
        return jsonify({'error': 'Plan item not found'}), 404
    plan = DietPlan.query.join(Meal).filter(Meal.id == item.meal_id, DietPlan.user_id == current_user_id).first()
    if not plan:
        return jsonify({'error': 'Unauthorized to delete this item'}), 403
    db.session.delete(item)
    db.session.commit()
    return jsonify({'success': True, 'message': 'Plan item removed'})

@app.route('/api/delete-all-logs', methods=['DELETE'])
@jwt_required()
def delete_all_logs():
    current_user_id = int(get_jwt_identity())
    try:
        # Delete all logs for this user
        FoodLog.query.filter_by(user_id=current_user_id).delete()
        db.session.commit()
        return jsonify({'success': True, 'message': 'All logs deleted'})
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/api/water', methods=['GET'])
@jwt_required()
def get_water():
    current_user_id = int(get_jwt_identity())
    today = datetime.utcnow().date()
    log = WaterLog.query.filter_by(user_id=current_user_id, date=today).first()
    return jsonify({'glasses': log.glasses if log else 0, 'goal': 8})

@app.route('/api/water', methods=['POST'])
@jwt_required()
def update_water():
    current_user_id = int(get_jwt_identity())
    data = request.get_json()
    action = data.get('action') # 'add' or 'remove'
    
    today = datetime.utcnow().date()
    log = WaterLog.query.filter_by(user_id=current_user_id, date=today).first()
    
    if not log:
        log = WaterLog(user_id=current_user_id, date=today, glasses=0)
        db.session.add(log)
    
    if action == 'add':
        log.glasses += 1
    elif action == 'remove' and log.glasses > 0:
        log.glasses -= 1
        
    db.session.commit()
    return jsonify({'success': True, 'glasses': log.glasses})

@app.route('/api/profile', methods=['GET'])
@jwt_required()
def get_profile():
    current_user_id = int(get_jwt_identity())
    user = User.query.get(current_user_id)
    if not user:
        return jsonify({'error': 'User not found'}), 404
    
    return jsonify({
        'success': True,
        'user': {'id': user.id, 'username': user.username, 'email': user.email, 'profile_image': user.profile_image}
    })

@app.route('/api/update-profile', methods=['PUT'])
@jwt_required()
def update_profile():
    current_user_id = int(get_jwt_identity())
    user = User.query.get(current_user_id)
    if not user:
        return jsonify({'error': 'User not found'}), 404
    
    data = request.get_json()
    
    if 'username' in data and data['username']:
        existing = User.query.filter(User.username == data['username'], User.id != current_user_id).first()
        if existing:
            return jsonify({'error': 'Username already taken'}), 400
        user.username = data['username']
        
    if 'email' in data and data['email']:
        existing = User.query.filter(User.email == data['email'], User.id != current_user_id).first()
        if existing:
            return jsonify({'error': 'Email already taken'}), 400
        user.email = data['email']
        
    if 'password' in data and data['password']:
        if len(data['password']) < 6:
             return jsonify({'error': 'Password must be at least 6 characters'}), 400
        user.password = generate_password_hash(data['password'])

    if 'profile_image' in data:
        user.profile_image = data['profile_image']
        
    try:
        db.session.commit()
        return jsonify({
            'success': True, 
            'message': 'Profile updated successfully',
            'user': {'id': user.id, 'username': user.username, 'email': user.email, 'profile_image': user.profile_image}
        })
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

# --- Admin API Routes ---

@app.route('/api/admin/login', methods=['POST'])
def admin_login():
    data = request.get_json()
    # Predefined Admin Credentials
    if data.get('email') == 'vaishnavichavan065@gmail.com' and data.get('password') == 'Vaishu@1234':
        # Create token with admin claim
        access_token = create_access_token(identity='admin', additional_claims={'is_admin': True})
        return jsonify({'success': True, 'access_token': access_token})
    return jsonify({'error': 'Invalid admin credentials'}), 401

@app.route('/api/admin/users', methods=['GET'])
@jwt_required()
def get_all_users_data():
    claims = get_jwt()
    if not claims.get('is_admin'):
        return jsonify({'error': 'Unauthorized access'}), 403
    
    search_query = request.args.get('q', '').lower()
    query = User.query
    if search_query:
        query = query.filter(User.username.ilike(f'%{search_query}%') | User.email.ilike(f'%{search_query}%'))
    users = query.order_by(User.id).all()
    users_data = []
    
    for user in users:
        # Get latest plan for goal
        plan = DietPlan.query.filter_by(user_id=user.id).order_by(DietPlan.created_at.desc()).first()
        goal = plan.goal if plan else "Not set"
        
        # Get today's logs
        today = datetime.utcnow().date()
        start_of_day = datetime.combine(today, datetime.min.time())
        
        today_logs = FoodLog.query.filter(
            FoodLog.user_id == user.id,
            FoodLog.date >= start_of_day
        ).all()
        
        # Correctly calculate total calories by summing only 'consumed' items
        total_calories = sum(l.calories for l in today_logs if l.status == 'consumed')
        
        logs_count = FoodLog.query.filter_by(user_id=user.id).count()

        users_data.append({
            'id': user.id,
            'username': user.username,
            'email': user.email,
            'profile_image': user.profile_image,
            'is_active': user.is_active,
            'goal': goal,
            'total_calories': total_calories,
            'logs_count': logs_count,
            'today_logs': [{
                'food': l.food_name,
                'calories': l.calories,
                'meal': l.meal_type,
                'time': l.date.strftime('%H:%M')
            } for l in today_logs]
        })
        
    return jsonify({'success': True, 'users': users_data})

@app.route('/api/admin/user/<int:user_id>/logs', methods=['GET'])
@jwt_required()
def get_user_logs_admin(user_id):
    claims = get_jwt()
    if not claims.get('is_admin'):
        return jsonify({'error': 'Unauthorized access'}), 403
    
    # Fetch all logs for the user, ordered by date
    logs = FoodLog.query.filter_by(user_id=user_id).order_by(FoodLog.date.desc()).all()
    
    logs_data = [{
        'id': l.id,
        'date': l.date.strftime('%Y-%m-%d'),
        'food_name': l.food_name,
        'meal_type': l.meal_type,
        'quantity': l.quantity,
        'calories': l.calories,
        'status': l.status
    } for l in logs]
    
    return jsonify({'success': True, 'logs': logs_data})

@app.route('/api/admin/user/<int:user_id>', methods=['DELETE'])
@jwt_required()
def delete_user_admin(user_id):
    claims = get_jwt()
    if not claims.get('is_admin'):
        return jsonify({'error': 'Unauthorized access'}), 403

    user = User.query.get(user_id)
    if not user:
        return jsonify({'error': 'User not found'}), 404
    
    # Manually delete related data to be safe, though cascade should work
    FoodLog.query.filter_by(user_id=user_id).delete()
    DietPlan.query.filter_by(user_id=user_id).delete()
    WaterLog.query.filter_by(user_id=user_id).delete()
    
    db.session.delete(user)
    db.session.commit()
    return jsonify({'success': True, 'message': 'User and all associated data have been permanently deleted.'})

@app.route('/api/admin/user/<int:user_id>/toggle-active', methods=['PUT'])
@jwt_required()
def toggle_user_active_admin(user_id):
    claims = get_jwt()
    if not claims.get('is_admin'):
        return jsonify({'error': 'Unauthorized access'}), 403
    user = User.query.get(user_id)
    if not user:
        return jsonify({'error': 'User not found'}), 404
    user.is_active = not user.is_active
    db.session.commit()
    status = "activated" if user.is_active else "disabled"
    return jsonify({'success': True, 'message': f'User account has been {status}.', 'is_active': user.is_active})

@app.route('/api/admin/settings', methods=['GET', 'POST'])
@jwt_required()
def handle_admin_settings():
    claims = get_jwt()
    if not claims.get('is_admin'):
        return jsonify({'error': 'Unauthorized access'}), 403
        
    if request.method == 'GET':
        settings = AdminSettings.query.all()
        return jsonify({'success': True, 'settings': {s.setting_key: s.setting_value for s in settings}})
        
    if request.method == 'POST':
        data = request.get_json()
        for key, value in data.items():
            setting = AdminSettings.query.filter_by(setting_key=key).first()
            if not setting:
                setting = AdminSettings(setting_key=key, setting_value=value)
                db.session.add(setting)
            else:
                setting.setting_value = value
        db.session.commit()
        return jsonify({'success': True, 'message': 'Settings saved'})

@app.route('/api/admin/profile', methods=['PUT'])
@jwt_required()
def update_admin_profile():
    claims = get_jwt()
    if not claims.get('is_admin'):
        return jsonify({'error': 'Unauthorized access'}), 403
    
    # This is a mock endpoint as admin is hardcoded.
    # In a real app, you would have an Admin model and update it here.
    data = request.get_json()
    if 'password' in data and data['password']:
        print(f"Admin password change requested to: {data['password']}")
        # Here you would hash the password and save it.
    if 'profile_image' in data:
        # You could store this in AdminSettings or an Admin model
        print("Admin profile image updated.")
    
    return jsonify({'success': True, 'message': 'Admin profile updated (mock response).'})

@app.route('/api/admin/foods', methods=['GET', 'POST'])
@jwt_required()
def handle_foods_admin():
    claims = get_jwt()
    if not claims.get('is_admin'):
        return jsonify({'error': 'Unauthorized access'}), 403
        
    if request.method == 'GET':
        foods = Food.query.order_by(Food.name).all()
        foods_data = [{
            'id': f.id, 'name': f.name, 'category': f.category, 'calories': f.calories, 
            'protein': f.protein, 'carbs': f.carbs, 'fat': f.fat, 'image': f.image
        } for f in foods]
        return jsonify({'success': True, 'foods': foods_data})
    
    if request.method == 'POST':
        data = request.get_json()
        if not data or not data.get('name') or not data.get('calories'):
            return jsonify({'error': 'Name and calories are required'}), 400
        new_food = Food(
            name=data['name'], category=data.get('category', 'general'), calories=data['calories'],
            protein=data.get('protein'), carbs=data.get('carbs'), fat=data.get('fat'), image=data.get('image')
        )
        db.session.add(new_food)
        db.session.commit()
        return jsonify({'success': True, 'message': 'Food added successfully', 'food_id': new_food.id}), 201

@app.route('/api/admin/food/<int:food_id>', methods=['PUT', 'DELETE'])
@jwt_required()
def handle_food_item_admin(food_id):
    claims = get_jwt()
    if not claims.get('is_admin'):
        return jsonify({'error': 'Unauthorized access'}), 403
    food = Food.query.get(food_id)
    if not food:
        return jsonify({'error': 'Food not found'}), 404
    if request.method == 'PUT':
        data = request.get_json()
        for key, value in data.items():
            if hasattr(food, key): setattr(food, key, value)
        db.session.commit()
        return jsonify({'success': True, 'message': 'Food updated successfully'})
    if request.method == 'DELETE':
        db.session.delete(food)
        db.session.commit()
        return jsonify({'success': True, 'message': 'Food deleted successfully'})

@app.route('/admin/analytics')
def admin_analytics_page():
    return render_template('admin_analytics.html')

@app.route('/api/admin/analytics-data', methods=['GET'])
@jwt_required()
def get_admin_analytics():
    claims = get_jwt()
    if not claims.get('is_admin'):
        return jsonify({'error': 'Unauthorized access'}), 403
        
    # 0. Totals
    total_users = db.session.query(func.count(User.id)).scalar() or 0
    total_logs = db.session.query(func.count(FoodLog.id)).scalar() or 0
    total_plans = db.session.query(func.count(DietPlan.id)).scalar() or 0
    total_calories = db.session.query(func.sum(FoodLog.calories)).scalar() or 0

    # 1. Meal Type Distribution
    meal_distribution_query = db.session.query(
        FoodLog.meal_type, func.count(FoodLog.id)
    ).group_by(FoodLog.meal_type).all()
    meal_counts = {mtype or 'Snacks': count for mtype, count in meal_distribution_query}

    # 2. Most Logged Foods
    most_logged_query = db.session.query(
        FoodLog.food_name, func.count(FoodLog.id).label('count')
    ).group_by(FoodLog.food_name).order_by(func.count(FoodLog.id).desc()).limit(5).all()
    most_logged_data = [{'food': name, 'count': count} for name, count in most_logged_query]

    # 3. Activity (Logs per day for last 7 days)
    today = datetime.utcnow().date()
    start_date = today - timedelta(days=6)
    
    activity_query = db.session.query(
        func.date(FoodLog.date), func.count(FoodLog.id)
    ).filter(
        FoodLog.date >= datetime.combine(start_date, datetime.min.time())
    ).group_by(func.date(FoodLog.date)).all()

    # Initialize dictionary for last 7 days with 0
    activity_data = { (start_date + timedelta(days=i)).strftime('%Y-%m-%d'): 0 for i in range(7) }
    
    for date_obj, count in activity_query:
        # Handle case where func.date returns a string (like in SQLite)
        date_str = date_obj.strftime('%Y-%m-%d') if isinstance(date_obj, (datetime, date)) else str(date_obj)
        if date_str in activity_data:
            activity_data[date_str] = count
            
    return jsonify({
        'success': True,
        'total_users': total_users,
        'meal_distribution': meal_counts,
        'most_logged_foods': most_logged_data,
        'activity_last_7_days': activity_data,
        'total_logs': total_logs,
        'total_plans': total_plans,
        'total_calories': total_calories
    })

# Global Error Handler to ensure JSON response
@app.errorhandler(Exception)
def handle_exception(e):
    if isinstance(e, HTTPException):
        return jsonify({"error": e.description}), e.code
    return jsonify({"error": str(e)}), 500

if __name__ == '__main__':
    app.run(debug=True)