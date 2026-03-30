"""
Web Application for AI Healthcare Assistant
Flask-based healthcare website with symptom search
"""

# Load environment variables from .env file
from dotenv import load_dotenv
load_dotenv()

from flask import Flask, render_template, request, jsonify, session, redirect
from supabase import create_client, Client
import os
from pathlib import Path
import sys
from datetime import datetime
import json

# Add src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

# Use Enhanced Predictor with full 774-disease coverage
from enhanced_predictor import EnhancedDiseasePredictor as DiseasePredictor
from personal_health import PersonalHealthProfile
from voice_assistant import VoiceAssistant, VoiceRecognitionHelper
from supabase_manager import get_supabase_manager

# Initialize Flask app
app = Flask(__name__)
app.secret_key = 'aihealth_secret_key_2024'

# ============ SUPABASE CONFIGURATION ============
# Configure Supabase for authentication and database
# Set environment variables:
# SUPABASE_URL: Your Supabase project URL
# SUPABASE_KEY: Your Supabase anonymous/public key

SUPABASE_URL = os.environ.get('SUPABASE_URL', '')
SUPABASE_KEY = os.environ.get('SUPABASE_KEY', '')
SUPABASE_SERVICE_ROLE_KEY = os.environ.get('SUPABASE_SERVICE_ROLE_KEY', '')

# Initialize Supabase client
supabase_client: Client = None

if SUPABASE_URL and SUPABASE_KEY:
    try:
        supabase_client = create_client(SUPABASE_URL, SUPABASE_KEY)
        print("✓ Supabase client initialized successfully!")
    except Exception as e:
        print(f"⚠ Warning: Could not initialize Supabase: {e}")
        print("Email features will be unavailable. Set SUPABASE_URL and SUPABASE_KEY environment variables.")
else:
    print("⚠ Warning: SUPABASE_URL or SUPABASE_KEY not set")
    print("Email features will be unavailable. Set environment variables to enable email functionality.")

# Get paths
project_root = Path(__file__).parent.absolute()
models_dir = os.path.join(str(project_root), "models")
models_path = os.path.join(models_dir, "trained_models.joblib")
profiles_dir = os.path.join(str(project_root), "profiles")

print(f"Project root: {project_root}")
print(f"Models directory: {models_dir}")

# Check for trained models locally
print("Checking for trained models...")
model_file = models_path if os.path.exists(models_path) else None

# Initialize predictor
predictor = None
health_manager = None
voice_assistant = None

try:
    if model_file and os.path.exists(model_file):
        predictor = DiseasePredictor(model_file)
        health_manager = PersonalHealthProfile(profiles_dir)
        voice_assistant = VoiceAssistant()
        print("✓ Models loaded successfully!")
        print("✓ Voice Assistant initialized!")
    else:
        print("⚠ Warning: Models file not found at:", models_path)
        print("Please train the models first by running: python src/train_model.py")
        print("Prediction features will be unavailable")
except FileNotFoundError as e:
    print(f"⚠ Warning: {e}")
    print("Models will be unavailable.")
except Exception as e:
    print(f"✗ Error loading models: {e}")
    print("Continuing with limited functionality...")


@app.route('/')
def home():
    """Home page"""
    if not predictor:
        return render_template('index.html', symptoms=[], error="Models not loaded. Please upload trained_models.joblib to models/ directory.")
    symptoms = sorted(predictor.get_all_symptoms())
    return render_template('index.html', symptoms=symptoms)


@app.route('/search_symptoms')
def search_symptoms():
    """API endpoint for symptom search"""
    if not predictor:
        return jsonify({'results': [], 'error': 'Models not loaded'})
    
    query = request.args.get('q', '').lower()
    symptoms = predictor.get_all_symptoms()
    
    # Filter symptoms based on search query
    matching = [s for s in symptoms if query in s.lower()][:15]
    
    return jsonify({
        'results': [{'name': s, 'display': s.replace('_', ' ').title()} for s in matching]
    })


@app.route('/predict', methods=['POST'])
def predict():
    """Predict disease based on symptoms"""
    if not predictor:
        return jsonify({
            'success': False,
            'error': 'Models not available. Please upload trained models.'
        }), 503
    
    try:
        data = request.json
        selected_symptoms = data.get('symptoms', {})
        duration = data.get('duration', '3-7')
        
        # Validate input
        if not selected_symptoms or sum(selected_symptoms.values()) == 0:
            return jsonify({
                'success': False,
                'error': 'Please select at least one symptom'
            }), 400
        
        # Make prediction
        result = predictor.predict_disease(selected_symptoms, duration=duration)
        
        if result:
            return jsonify({
                'success': True,
                'predicted_disease': result['predicted_disease'],
                'confidence': round(result['confidence'], 2),
                'duration': duration,
                'top_3': [
                    {'disease': d, 'probability': round(p, 2)}
                    for d, p in result['top_3']
                ],
                'solutions': result.get('solutions', {})
            })
        else:
            return jsonify({
                'success': False,
                'error': 'Prediction failed. Please try again.'
            }), 500
    
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/general_predict', methods=['GET', 'POST'])
def general_predict():
    """General prediction page"""
    if not predictor:
        return render_template('general_predict.html', symptoms=[], error="Models not loaded. Please check back later.")
    
    if request.method == 'GET':
        symptoms = sorted(predictor.get_all_symptoms())
        return render_template('general_predict.html', symptoms=symptoms)
    
    return predict()


@app.route('/personal_predict', methods=['GET', 'POST'])
def personal_predict():
    """Personal prediction page"""
    if not predictor:
        return render_template('personal_predict.html', symptoms=[], profiles=[], error="Models not loaded. Please check back later.")
    
    if request.method == 'GET':
        symptoms = sorted(predictor.get_all_symptoms())
        profiles = health_manager.get_available_profiles() if health_manager else []
        return render_template('personal_predict.html', symptoms=symptoms, profiles=profiles)
    
    # Handle prediction
    return predict()


@app.route('/profile/create', methods=['POST'])
def create_profile():
    """Create new user profile and save to Supabase"""
    try:
        if 'email' not in session:
            return jsonify({'success': False, 'error': 'Not authenticated'}), 401
        
        data = request.json
        name = data.get('name', '').strip()
        age = data.get('age', 0)
        previous_diseases = data.get('previous_diseases', '').split(',')
        previous_diseases = [d.strip() for d in previous_diseases if d.strip()]
        
        # Validate
        is_valid, error_msg = health_manager.validate_profile(name, age)
        if not is_valid:
            return jsonify({'success': False, 'error': error_msg}), 400
        
        # Get user info from session
        email = session.get('email')
        user_id = session.get('user_id', '')
        fullname = session.get('fullname', '')
        
        print(f"\nCREATE_PROFILE called:")
        print(f"  Email: {email}")
        print(f"  Profile Name: {name}")
        print(f"  Age: {age}")
        print(f"  Previous Diseases: {previous_diseases}")
        
        # Save profile to Supabase
        supabase_manager = get_supabase_manager()
        result = supabase_manager.save_profile(
            email=email,
            profile_name=name,
            age=int(age),
            previous_diseases=previous_diseases,
            user_id=user_id
        )
        
        print(f"  Supabase Result: {result}")
        
        if result['success']:
            return jsonify({
                'success': True,
                'profile': {
                    'name': name,
                    'age': int(age),
                    'previous_diseases': previous_diseases,
                    'created_date': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                }
            })
        else:
            return jsonify({'success': False, 'error': result.get('error', 'Failed to save profile')}), 400
    except Exception as e:
        print(f"Error in create_profile: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/profile/list', methods=['GET'])
def list_profiles():
    """List profiles for current user from Supabase"""
    try:
        if 'email' not in session:
            return jsonify({'success': False, 'error': 'Not authenticated'}), 401
        
        email = session.get('email')
        
        print(f"\nLIST_PROFILES called:")
        print(f"  Email: {email}")
        
        # Get profiles from Supabase
        supabase_manager = get_supabase_manager()
        result = supabase_manager.get_user_profiles(email)
        
        print(f"  Supabase Result: {result}")
        
        if result['success']:
            # Extract just the profile names
            profile_names = [profile.get('profile_name') for profile in result.get('data', [])]
            return jsonify({
                'success': True,
                'profiles': profile_names
            })
        else:
            return jsonify({'success': False, 'error': result.get('error', 'Failed to retrieve profiles')}), 400
    except Exception as e:
        print(f"Error in list_profiles: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/profile/load/<profile_name>', methods=['GET'])
def load_profile(profile_name):
    """Load user profile from Supabase"""
    try:
        if 'email' not in session:
            return jsonify({'success': False, 'error': 'Not authenticated'}), 401
        
        email = session.get('email')
        
        print(f"\nLOAD_PROFILE called:")
        print(f"  Email: {email}")
        print(f"  Profile Name: {profile_name}")
        
        # Get profile from Supabase
        supabase_manager = get_supabase_manager()
        result = supabase_manager.get_profile(email, profile_name)
        
        print(f"  Supabase Result: {result}")
        
        if result['success']:
            profile_data = result.get('data', {})
            return jsonify({
                'success': True,
                'profile': {
                    'name': profile_data.get('profile_name'),
                    'age': profile_data.get('age'),
                    'previous_diseases': profile_data.get('previous_diseases', []),
                    'created_date': profile_data.get('created_at', '')
                }
            })
        else:
            return jsonify({'success': False, 'error': 'Profile not found'}), 404
    except Exception as e:
        print(f"Error in load_profile: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/profile/save_prediction', methods=['POST'])
def save_prediction():
    """Save prediction to Supabase with profile name"""
    if 'email' not in session:
        return jsonify({'success': False, 'error': 'Not authenticated'}), 401
    
    try:
        data = request.json
        disease = data.get('disease', '')
        confidence = data.get('confidence', 0)
        duration = data.get('duration', '3-7')
        symptoms = data.get('symptoms', [])
        profile_name = data.get('profile_name', 'Default')  # NEW: Get profile name
        
        email = session.get('email')
        fullname = session.get('fullname', 'Unknown')
        
        print(f"\nSAVE_PREDICTION called:")
        print(f"  Email: {email}")
        print(f"  Profile Name: {profile_name}")  # NEW: Log profile name
        print(f"  Disease: {disease}")
        print(f"  Confidence: {confidence}")
        print(f"  Symptoms: {symptoms}")
        
        # Calculate risk (default values)
        risk_level = 'MEDIUM'
        risk_score = 50
        
        # Save to Supabase
        if supabase_client:
            try:
                supabase_manager = get_supabase_manager()
                print(f"  Calling supabase_manager.save_prediction()...")
                
                result = supabase_manager.save_prediction(
                    email=email,
                    fullname=fullname,
                    profile_name=profile_name,  # NEW: Pass profile name
                    disease=disease,
                    confidence=confidence,
                    risk_level=risk_level,
                    risk_score=risk_score,
                    duration=duration,
                    symptoms=symptoms if isinstance(symptoms, list) else [symptoms]
                )
                
                print(f"  Supabase result: {result}")
                
                return jsonify({
                    'success': True,
                    'risk_level': risk_level,
                    'risk_score': risk_score
                })
            except Exception as e:
                print(f"ERROR saving to Supabase: {e}")
                import traceback
                traceback.print_exc()
                return jsonify({'success': False, 'error': f'Failed to save prediction: {str(e)}'}), 500
        else:
            print(f"ERROR: Supabase client not initialized!")
            return jsonify({'success': False, 'error': 'Database not available'}), 503
            
    except Exception as e:
        print(f"ERROR: Save prediction error: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500


# ============ AUTHENTICATION ROUTES ============

# Simple user database (stores users locally)
USERS_FILE = os.path.join(str(project_root), "users.json")

def load_users():
    """Load users from local JSON file"""
    if os.path.exists(USERS_FILE):
        try:
            with open(USERS_FILE, 'r') as f:
                return json.load(f)
        except:
            return {}
    return {}

def save_users(users):
    """Save users to local JSON file"""
    try:
        with open(USERS_FILE, 'w') as f:
            json.dump(users, f, indent=2)
        return True
    except Exception as e:
        print(f"Error saving users: {e}")
        return False

@app.route('/login')
def login_page():
    """Login page"""
    if 'user_id' in session:
        return redirect('/personal_predict')
    return render_template('login.html')

@app.route('/signup')
def signup_page():
    """Sign up page"""
    if 'user_id' in session:
        return redirect('/personal_predict')
    return render_template('signup.html')

@app.route('/api/auth/signup', methods=['POST'])
def signup():
    """Register new user - Supabase backend"""
    try:
        data = request.json
        fullname = data.get('fullname', '').strip()
        email = data.get('email', '').strip().lower()
        password = data.get('password', '').strip()
        
        # Validate input
        if not fullname or not email or not password:
            return jsonify({'success': False, 'error': 'All fields are required'}), 400
        
        if len(password) < 8:
            return jsonify({'success': False, 'error': 'Password must be at least 8 characters'}), 400
        
        # Validate email format
        email_regex = r'^[^\s@]+@[^\s@]+\.[^\s@]+$'
        if not __import__('re').match(email_regex, email):
            return jsonify({'success': False, 'error': 'Invalid email format'}), 400
        
        # Check if Supabase is configured
        if not supabase_client:
            return jsonify({'success': False, 'error': 'Authentication service not available'}), 503
        
        # Check if email already exists
        supabase_manager = get_supabase_manager()
        check_result = supabase_manager.check_email_exists(email)
        
        if not check_result.get('success'):
            return jsonify({'success': False, 'error': 'Could not verify email availability'}), 500
        
        if check_result.get('exists'):
            return jsonify({'success': False, 'error': 'Email already registered'}), 409
        
        # Create new user
        import hashlib
        user_id = hashlib.md5(email.encode()).hexdigest()[:12]
        password_hash = hashlib.sha256(password.encode()).hexdigest()
        
        # Save to Supabase
        result = supabase_manager.create_user(
            email=email,
            fullname=fullname,
            password_hash=password_hash,
            user_id=user_id
        )
        
        if result.get('success'):
            return jsonify({
                'success': True,
                'message': 'Account created successfully! Please login.'
            }), 201
        else:
            return jsonify({'success': False, 'error': result.get('error', 'Failed to create account')}), 500
            
    except Exception as e:
        print(f"Signup error: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/auth/login', methods=['POST'])
def login():
    """Login user - Supabase backend"""
    try:
        data = request.json
        email = data.get('email', '').strip().lower()
        password = data.get('password', '').strip()
        
        # Validate input
        if not email or not password:
            return jsonify({'success': False, 'error': 'Username and password required'}), 400
        
        # Check if Supabase is configured
        if not supabase_client:
            return jsonify({'success': False, 'error': 'Authentication service not available'}), 503
        
        # Verify password and get user
        import hashlib
        password_hash = hashlib.sha256(password.encode()).hexdigest()
        
        supabase_manager = get_supabase_manager()
        result = supabase_manager.verify_user_password(email, password_hash)
        
        if not result.get('success'):
            return jsonify({'success': False, 'error': 'Invalid email or password'}), 401
        
        user = result.get('user')
        
        # Update last login
        supabase_manager.update_user_last_login(email)
        
        # Create session
        session['user_id'] = user['user_id']
        session['email'] = email
        session['fullname'] = user['fullname']
        session.permanent = True
        
        return jsonify({
            'success': True,
            'message': 'Login successful!',
            'user': {
                'user_id': user['user_id'],
                'fullname': user['fullname'],
                'email': email
            }
        }), 200
        
    except Exception as e:
        print(f"Login error: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/auth/logout', methods=['POST'])
def logout():
    """Logout user"""
    try:
        session.clear()
        return jsonify({'success': True, 'message': 'Logged out successfully'}), 200
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/auth/check', methods=['GET'])
def check_auth():
    """Check if user is logged in"""
    if 'user_id' in session:
        return jsonify({
            'success': True,
            'authenticated': True,
            'user': {
                'user_id': session.get('user_id'),
                'fullname': session.get('fullname'),
                'email': session.get('email')
            }
        }), 200
    else:
        return jsonify({'success': True, 'authenticated': False}), 200


@app.route('/about')
def about():
    """About page"""
    return render_template('about.html')


@app.route('/contact')
def contact():
    """Contact page"""
    return render_template('contact.html')


@app.route('/api/contact/submit', methods=['POST'])
def submit_contact():
    """Handle contact form submissions using Supabase"""
    try:
        data = request.json
        email = data.get('email', '').strip()
        subject = data.get('subject', '').strip()
        message_text = data.get('message', '').strip()
        
        # Validate input
        if not email or not subject or not message_text:
            return jsonify({
                'success': False,
                'error': 'Please fill in all required fields'
            }), 400
        
        # Validate email format
        if '@' not in email or '.' not in email.split('@')[-1]:
            return jsonify({
                'success': False,
                'error': 'Please enter a valid email address'
            }), 400
        
        # Check if Supabase is configured
        if not supabase_client:
            return jsonify({
                'success': False,
                'error': 'Contact service is not configured. Please try again later.'
            }), 503
        
        try:
            # Store contact form submission in Supabase
            contact_data = {
                'email': email,
                'subject': subject,
                'message': message_text,
                'created_at': datetime.now().isoformat(),
                'ip_address': request.remote_addr,
                'user_agent': request.headers.get('User-Agent', ''),
                'status': 'received'
            }
            
            # Insert into contact_forms table
            response = supabase_client.table('contact_forms').insert(contact_data).execute()
            
            if response.data:
                # Send email notification using Supabase Auth
                try:
                    # Try to send email using Supabase functions or admin API
                    send_email_notification(email, subject, message_text)
                except Exception as e:
                    print(f"Warning: Could not send email notification: {e}")
                
                return jsonify({
                    'success': True,
                    'message': 'Thank you! Your message has been received. We will get back to you soon.'
                }), 200
            else:
                return jsonify({
                    'success': False,
                    'error': 'Failed to save your message. Please try again.'
                }), 500
                
        except Exception as e:
            print(f"Error storing contact form in Supabase: {e}")
            return jsonify({
                'success': False,
                'error': f'Failed to submit contact form: {str(e)}'
            }), 500
            
    except Exception as e:
        print(f"Error processing contact form: {e}")
        return jsonify({
            'success': False,
            'error': 'An error occurred while processing your request'
        }), 500


def send_email_notification(user_email, subject, message):
    """Send email notification using Supabase"""
    try:
        if not supabase_client:
            return False
        
        # You can use Supabase Edge Functions to send emails
        # Or integrate with SendGrid/other email service through Supabase
        
        # Example: Call a Supabase Edge Function
        # response = supabase_client.functions.invoke('send-email', {
        #     'to': user_email,
        #     'subject': subject,
        #     'body': message
        # })
        
        # For now, log the notification request
        print(f"Email notification queued for {user_email}: {subject}")
        return True
        
    except Exception as e:
        print(f"Error sending email notification: {e}")
        return False


@app.route('/api/contact/list', methods=['GET'])
def list_contacts():
    """Retrieve contact form submissions from Supabase (Admin only)"""
    try:
        if not supabase_client:
            return jsonify({
                'success': False,
                'error': 'Service not available'
            }), 503
        
        # TODO: Add authentication check here
        # Only allow authenticated admins to view submissions
        
        response = supabase_client.table('contact_forms').select('*').execute()
        
        if response.data:
            return jsonify({
                'success': True,
                'contacts': response.data,
                'count': len(response.data)
            }), 200
        else:
            return jsonify({
                'success': True,
                'contacts': [],
                'count': 0
            }), 200
            
    except Exception as e:
        print(f"Error retrieving contacts: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.template_filter('capitalize_words')
def capitalize_words(text):
    """Filter to capitalize words"""
    return text.replace('_', ' ').title()


# ============ VOICE ASSISTANT ROUTES ============

@app.route('/voice_assistant')
def voice_assistant_page():
    """Voice Assistant interface page"""
    if not predictor or not voice_assistant:
        return render_template('voice_assistant.html', error="Voice Assistant not available")
    return render_template('voice_assistant.html')


@app.route('/api/voice/predict', methods=['POST'])
def voice_predict():
    """
    API endpoint for voice-based prediction
    Accepts transcribed text and returns prediction with voice response
    """
    if not predictor or not voice_assistant:
        return jsonify({
            'success': False,
            'error': 'Voice Assistant not available'
        }), 503
    
    try:
        data = request.json
        symptom_text = data.get('symptoms', '').strip()
        
        if not symptom_text:
            return jsonify({
                'success': False,
                'error': 'Please provide symptom information'
            }), 400
        
        # Format and extract symptoms from natural language text
        formatted_text = VoiceRecognitionHelper.format_transcription(symptom_text)
        extracted_symptoms = VoiceRecognitionHelper.extract_symptoms_from_text(formatted_text)
        
        # Convert extracted symptoms to format expected by predictor
        symptom_dict = {symptom: True for symptom in extracted_symptoms}
        
        if not symptom_dict:
            return jsonify({
                'success': False,
                'error': 'Could not identify any symptoms. Please try again.'
            }), 400
        
        # Make prediction
        result = predictor.predict_disease(symptom_dict, duration='3-7')
        
        if result:
            predicted_disease = result['predicted_disease']
            confidence = result['confidence']
            
            # Generate natural voice response
            voice_response = voice_assistant.generate_voice_response(predicted_disease, confidence * 100)
            
            # Generate audio file for response
            audio_file = voice_assistant.text_to_speech_file(voice_response)
            
            return jsonify({
                'success': True,
                'recognized_symptoms': list(extracted_symptoms.keys()),
                'predicted_disease': predicted_disease,
                'confidence': round(confidence * 100, 2),
                'voice_response': voice_response,
                'audio_file': audio_file if audio_file else None,
                'top_3': [
                    {'disease': d, 'probability': round(p * 100, 2)}
                    for d, p in result['top_3']
                ],
                'solutions': result.get('solutions', {})
            })
        else:
            return jsonify({
                'success': False,
                'error': 'Prediction failed. Please try again.'
            }), 500
    
    except Exception as e:
        print(f"Voice prediction error: {e}")
        return jsonify({
            'success': False,
            'error': f'Error processing request: {str(e)}'
        }), 500


@app.route('/api/voice/speak', methods=['POST'])
def voice_speak():
    """
    API endpoint to generate speech from text
    """
    if not voice_assistant:
        return jsonify({
            'success': False,
            'error': 'Voice Assistant not available'
        }), 503
    
    try:
        data = request.json
        text = data.get('text', '').strip()
        
        if not text:
            return jsonify({
                'success': False,
                'error': 'No text provided'
            }), 400
        
        # Generate audio file
        audio_file = voice_assistant.text_to_speech_file(text)
        
        if audio_file:
            return jsonify({
                'success': True,
                'audio_file': audio_file
            })
        else:
            return jsonify({
                'success': False,
                'error': 'Failed to generate audio'
            }), 500
    
    except Exception as e:
        print(f"Voice speak error: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/voice/health_tip', methods=['GET'])
def voice_health_tip():
    """
    API endpoint to get random health tip with voice
    """
    if not voice_assistant:
        return jsonify({
            'success': False,
            'error': 'Voice Assistant not available'
        }), 503
    
    try:
        import random
        
        health_tips = [
            "Drink at least 8 glasses of water daily to stay hydrated.",
            "Get 7 to 9 hours of sleep every night for better health.",
            "Exercise for at least 30 minutes most days of the week.",
            "Eat a balanced diet rich in fruits, vegetables, and whole grains.",
            "Wash your hands regularly to prevent infections.",
            "Take breaks from screen time to reduce eye strain.",
            "Practice meditation and deep breathing for mental health.",
            "Avoid smoking and limit alcohol consumption.",
            "Maintain good posture to prevent back pain.",
            "Get regular health checkups and vaccinations.",
        ]
        
        tip = random.choice(health_tips)
        audio_file = voice_assistant.text_to_speech_file(tip)
        
        return jsonify({
            'success': True,
            'tip': tip,
            'audio_file': audio_file
        })
    
    except Exception as e:
        print(f"Health tip error: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


# ============ ADMIN DASHBOARD ROUTES ============

@app.route('/admin/contact-submissions')
def admin_contact_submissions():
    """Admin dashboard for contact form submissions"""
    # TODO: Add authentication check
    # For now, return template
    try:
        if not supabase_client:
            return render_template('admin_submissions.html', 
                                 error="Supabase not configured",
                                 submissions=[],
                                 stats={})
        
        # Get all submissions
        response = supabase_client.table('contact_forms')\
            .select('*')\
            .order('created_at', desc=True)\
            .execute()
        
        submissions = response.data if response.data else []
        
        # Calculate stats
        total = len(submissions)
        responded = sum(1 for s in submissions if s.get('response_sent'))
        pending = total - responded
        
        stats = {
            'total': total,
            'responded': responded,
            'pending': pending,
            'response_rate': round((responded / total * 100) if total > 0 else 0, 2)
        }
        
        return render_template('admin_submissions.html', 
                             submissions=submissions,
                             stats=stats)
        
    except Exception as e:
        print(f"Error loading admin dashboard: {e}")
        return render_template('admin_submissions.html',
                             error=str(e),
                             submissions=[],
                             stats={})


@app.route('/api/admin/contact/<int:form_id>/mark-responded', methods=['POST'])
def mark_contact_responded(form_id: int):
    """Mark contact form as responded"""
    try:
        if not supabase_client:
            return jsonify({
                'success': False,
                'error': 'Service not available'
            }), 503
        
        data = request.json
        admin_notes = data.get('admin_notes', '')
        
        response = supabase_client.table('contact_forms')\
            .update({
                'response_sent': True,
                'status': 'responded',
                'admin_notes': admin_notes
            })\
            .eq('id', form_id)\
            .execute()
        
        # Supabase returns data even on successful updates
        return jsonify({'success': True, 'message': 'Contact marked as responded'}), 200
            
    except Exception as e:
        print(f"Error marking contact responded: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/admin/contact/<int:form_id>/delete', methods=['DELETE'])
def delete_contact(form_id: int):
    """Delete contact form submission"""
    try:
        if not supabase_client:
            return jsonify({
                'success': False,
                'error': 'Service not available'
            }), 503
        
        response = supabase_client.table('contact_forms')\
            .delete()\
            .eq('id', form_id)\
            .execute()
        
        return jsonify({'success': True}), 200
            
    except Exception as e:
        print(f"Error deleting contact: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500


# ============ PREDICTION API ROUTES ============

@app.route('/api/predictions', methods=['GET'])
def get_predictions():
    """Get all predictions for logged-in user"""
    try:
        if 'email' not in session:
            return jsonify({'success': False, 'error': 'Not authenticated'}), 401
        
        if not supabase_client:
            return jsonify({'success': False, 'error': 'Supabase not configured'}), 503
        
        email = session.get('email')
        print(f"\nGET_PREDICTIONS called for email: {email}")
        
        supabase_manager = get_supabase_manager()
        limit = request.args.get('limit', 50, type=int)
        offset = request.args.get('offset', 0, type=int)
        
        result = supabase_manager.get_user_predictions(
            email=email,
            limit=limit,
            offset=offset
        )
        
        print(f"  Result: {result}")
        
        return jsonify(result), 200 if result.get('success') else 500
        
    except Exception as e:
        print(f"ERROR fetching predictions: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/predictions/<int:prediction_id>', methods=['GET'])
def get_prediction(prediction_id: int):
    """Get a specific prediction"""
    try:
        if 'email' not in session:
            return jsonify({'success': False, 'error': 'Not authenticated'}), 401
        
        if not supabase_client:
            return jsonify({'success': False, 'error': 'Supabase not configured'}), 503
        
        supabase_manager = get_supabase_manager()
        result = supabase_manager.get_prediction_by_id(prediction_id)
        
        # Verify the prediction belongs to the user
        if result.get('success') and result.get('data'):
            if result['data'].get('email') != session.get('email'):
                return jsonify({'success': False, 'error': 'Unauthorized'}), 403
        
        return jsonify(result), 200 if result.get('success') else 404
        
    except Exception as e:
        print(f"Error fetching prediction: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/predictions/statistics', methods=['GET'])
def get_prediction_statistics():
    """Get prediction statistics for logged-in user"""
    try:
        if 'email' not in session:
            return jsonify({'success': False, 'error': 'Not authenticated'}), 401
        
        if not supabase_client:
            return jsonify({'success': False, 'error': 'Supabase not configured'}), 503
        
        supabase_manager = get_supabase_manager()
        result = supabase_manager.get_prediction_statistics(email=session.get('email'))
        
        return jsonify(result), 200 if result.get('success') else 500
        
    except Exception as e:
        print(f"Error fetching prediction statistics: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500


if __name__ == '__main__':
    print("\n" + "="*60)
    print("AI HEALTHCARE ASSISTANT - WEB SERVER")
    print("="*60)
    print("\nStarting web server...")
    
    # Get PORT from environment or use default
    port = int(os.environ.get('PORT', 5000))
    
    # Determine host based on environment
    host = '0.0.0.0' if os.environ.get('RENDER') else 'localhost'
    
    if host == 'localhost':
        print("📱 Open browser: http://localhost:5000")
    else:
        print(f"🚀 Server running on port {port} (Render deployment)")
    
    print("="*60 + "\n")
    
    # Debug mode only for local development
    debug_mode = not os.environ.get('RENDER')
    app.run(debug=debug_mode, host=host, port=port)
