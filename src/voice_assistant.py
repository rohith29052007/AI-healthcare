"""
Voice Assistant Module
Handles speech-to-text and text-to-speech conversions for Healthcare Assistant
"""

try:
    import pyttsx3
    PYTTSX3_AVAILABLE = True
except ImportError:
    PYTTSX3_AVAILABLE = False
    print("Warning: pyttsx3 not available. Local TTS disabled.")

try:
    from gtts import gTTS
    GTTS_AVAILABLE = True
except ImportError:
    GTTS_AVAILABLE = False
    print("Warning: gTTS not available. Cloud TTS disabled.")

import os
import tempfile
from pathlib import Path


class VoiceAssistant:
    """Class to handle voice interactions for healthcare assistant"""
    
    def __init__(self):
        """Initialize voice assistant with TTS engine"""
        self.engine = None
        self.tts_available = False
        
        if PYTTSX3_AVAILABLE:
            try:
                self.engine = pyttsx3.init()
                self.engine.setProperty('rate', 150)  # Speed of speech
                self.engine.setProperty('volume', 0.9)  # Volume (0.0 to 1.0)
                self.tts_available = True
            except Exception as e:
                print(f"Warning: Could not initialize pyttsx3: {e}")
                self.tts_available = False
        else:
            print("Info: pyttsx3 not available. Install with: pip install pyttsx3")
    
    def text_to_speech_offline(self, text):
        """
        Convert text to speech using pyttsx3 (offline, local)
        
        Args:
            text: Text to convert to speech
            
        Returns:
            None (plays audio directly)
        """
        if not self.tts_available:
            print("TTS not available")
            return
        
        try:
            self.engine.say(text)
            self.engine.runAndWait()
        except Exception as e:
            print(f"Error in TTS: {e}")
    
    def text_to_speech_file(self, text, output_file=None):
        """
        Convert text to speech and save as MP3 file using gTTS
        Better for web applications
        
        Args:
            text: Text to convert to speech
            output_file: Path to save MP3 file
            
        Returns:
            Path to saved MP3 file or None if gTTS not available
        """
        if not GTTS_AVAILABLE:
            print("Warning: gTTS not available. Install with: pip install gTTS")
            return None
            
        try:
            if output_file is None:
                # Create temp file in web-accessible location
                temp_dir = tempfile.gettempdir()
                output_file = os.path.join(temp_dir, 'voice_response.mp3')
            
            tts = gTTS(text=text, lang='en', slow=False)
            tts.save(output_file)
            return output_file
            
        except Exception as e:
            print(f"Error in gTTS: {e}")
            return None
    
    def process_symptom_text(self, symptom_text):
        """
        Process user's symptom input and extract symptom keywords
        
        Args:
            symptom_text: Raw text input from user
            
        Returns:
            List of extracted symptom keywords
        """
        # Common symptom keywords to extract
        symptom_keywords = {
            'fever': ['fever', 'high temperature', 'hot'],
            'cough': ['cough', 'coughing', 'persistent cough'],
            'headache': ['headache', 'head pain', 'migraine'],
            'body ache': ['body ache', 'body pain', 'sore muscles', 'aching'],
            'sore throat': ['sore throat', 'throat pain', 'throat ache'],
            'runny nose': ['runny nose', 'nasal congestion', 'stuffy nose'],
            'fatigue': ['fatigue', 'tired', 'exhaustion', 'weakness'],
            'nausea': ['nausea', 'feeling sick', 'queasy'],
            'vomiting': ['vomiting', 'throwing up'],
            'diarrhea': ['diarrhea', 'loose motions'],
            'constipation': ['constipation', 'difficulty bowel'],
            'chest pain': ['chest pain', 'chest ache'],
            'shortness of breath': ['shortness of breath', 'breathless', 'breathing difficulty'],
            'dizziness': ['dizziness', 'dizzy', 'vertigo'],
            'rash': ['rash', 'skin rash', 'red spots'],
        }
        
        text_lower = symptom_text.lower()
        extracted_symptoms = []
        
        for symptom, keywords in symptom_keywords.items():
            for keyword in keywords:
                if keyword in text_lower:
                    extracted_symptoms.append(symptom)
                    break
        
        return list(set(extracted_symptoms))  # Remove duplicates
    
    def generate_voice_response(self, disease_prediction, confidence):
        """
        Generate natural voice response for disease prediction
        
        Args:
            disease_prediction: Predicted disease name
            confidence: Confidence score (0-100)
            
        Returns:
            Natural language response text
        """
        confidence_level = "high" if confidence > 70 else "moderate" if confidence > 50 else "low"
        
        response = f"Based on your symptoms, you may have {disease_prediction}. "
        response += f"The confidence level is {confidence_level}. "
        response += "Please consult with a healthcare professional for accurate diagnosis and treatment. "
        response += "In case of emergency, please contact your nearest hospital immediately."
        
        return response


class VoiceRecognitionHelper:
    """Helper class for voice recognition processing on server side"""
    
    @staticmethod
    def format_transcription(raw_text):
        """
        Clean and format transcribed text
        
        Args:
            raw_text: Raw transcription from STT service
            
        Returns:
            Cleaned and formatted text
        """
        # Convert to lowercase for symptom matching
        formatted = raw_text.strip().lower()
        
        # Remove common filler words
        fillers = ['uh', 'um', 'like', 'you know', 'basically', 'actually']
        for filler in fillers:
            formatted = formatted.replace(filler, '')
        
        # Clean up extra spaces
        formatted = ' '.join(formatted.split())
        
        return formatted
    
    @staticmethod
    def extract_symptoms_from_text(text):
        """
        Extract symptom information from natural language text
        
        Args:
            text: Natural language text from user
            
        Returns:
            Dictionary with extracted symptom information
        """
        symptom_patterns = {
            'fever': r'fever|temperature|hot|warm',
            'cough': r'cough|coughing',
            'headache': r'head(?:ache)?|migraine',
            'body.*ache': r'body\s+ache|muscle\s+pain|sore',
            'sore_throat': r'sore throat|throat.*pain',
            'runny_nose': r'runny|nose|congestion|stuffy',
            'fatigue': r'tired|fatigue|weak|exhausted',
            'nausea': r'nausea|sick|queasy',
            'vomiting': r'vomit|throw.*up',
            'diarrhea': r'diarrhea|loose motion',
            'chest_pain': r'chest.*pain|chest.*ache',
            'shortness_breath': r'breath|breathing.*difficult|short.*breath',
        }
        
        import re
        text_lower = text.lower()
        extracted = {}
        
        for symptom, pattern in symptom_patterns.items():
            if re.search(pattern, text_lower):
                extracted[symptom] = True
        
        return extracted
