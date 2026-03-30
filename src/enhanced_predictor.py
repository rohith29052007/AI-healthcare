"""
Enhanced Predictor with Full 774-Disease Coverage
Combines ML predictions (100 diseases) with Excel symptom matching (774 diseases)
"""

import numpy as np
import pandas as pd
import joblib
import os
import sys
from pathlib import Path
from difflib import SequenceMatcher

try:
    from recommendations import get_disease_solutions, load_diseases_from_excel
except ImportError:
    from .recommendations import get_disease_solutions, load_diseases_from_excel


class EnhancedDiseasePredictor:
    """Enhanced predictor using ML + Excel symptom database"""
    
    def __init__(self, models_path):
        """Initialize with trained models and Excel data"""
        self.models_path = models_path
        self.models = None
        self.feature_names = None
        self.disease_encoder = None
        self.selector = None
        
        # Load Excel diseases for expanded coverage
        self.excel_diseases = load_diseases_from_excel()
        self.excel_symptoms_db = self._build_symptom_database()
        
        self.load_models()
    
    def _build_symptom_database(self):
        """Build symptom index from Excel data"""
        symptom_db = {}
        
        for disease, data in self.excel_diseases.items():
            symptoms = data.get('symptoms', [])
            for symptom in symptoms:
                symptom_lower = symptom.lower().strip()
                if symptom_lower not in symptom_db:
                    symptom_db[symptom_lower] = []
                if disease not in symptom_db[symptom_lower]:
                    symptom_db[symptom_lower].append(disease)
        
        return symptom_db
    
    def load_models(self):
        """Load trained models"""
        try:
            if not os.path.exists(self.models_path):
                raise FileNotFoundError(f"Models file not found: {self.models_path}")
            
            data = joblib.load(self.models_path)
            self.models = data['models']
            self.feature_names = data['feature_names']
            self.disease_encoder = data['disease_encoder']
            self.selector = data.get('selector', None)
            
            print(f"[OK] Enhanced Predictor initialized:")
            print(f"    ML Models trained on: {len(self.disease_encoder.classes_)} diseases")
            print(f"    Excel database has: {len(self.excel_diseases)} diseases")
            print(f"    Total coverage: {len(self.disease_encoder.classes_) + len(self.excel_diseases)} diseases")
            print(f"    Features: {len(self.feature_names)}")
            
        except Exception as e:
            print(f"Error loading models: {e}")
            raise
    
    def predict_disease(self, symptoms_dict, model_name='random_forest', duration='3-7'):
        """
        Enhanced prediction using ML + Excel matching
        
        Args:
            symptoms_dict: Dictionary with symptoms as keys (0 or 1)
            model_name: ML model to use
            duration: Symptom duration
        
        Returns:
            Dictionary with predictions and recommendations for ALL 774 diseases
        """
        try:
            # Get ML predictions for 100 trained diseases
            ml_predictions = self._get_ml_predictions(symptoms_dict, model_name, duration)
            
            # Get Excel-based matches for all 774 diseases
            excel_matches = self._get_excel_matches(symptoms_dict)
            
            # Combine both approaches
            combined_predictions = self._combine_predictions(ml_predictions, excel_matches)
            
            return combined_predictions
            
        except Exception as e:
            print(f"Error in enhanced prediction: {e}")
            return None
    
    def _get_ml_predictions(self, symptoms_dict, model_name, duration):
        """Get predictions from trained ML models"""
        try:
            feature_vector = self._create_feature_vector(symptoms_dict)
            
            if self.selector:
                feature_vector = self.selector.transform(feature_vector.reshape(1, -1))[0]
            
            if model_name not in self.models:
                model_name = 'random_forest'
            
            model = self.models[model_name]
            prediction = model.predict(feature_vector.reshape(1, -1))
            predicted_disease = self.disease_encoder.inverse_transform(prediction)[0]
            
            if hasattr(model, 'predict_proba'):
                probabilities = model.predict_proba(feature_vector.reshape(1, -1))[0]
            else:
                decision_scores = model.decision_function(feature_vector.reshape(1, -1))
                probabilities = self._normalize_scores(decision_scores)
            
            # Get top 5 from ML models
            top_indices = np.argsort(probabilities)[::-1][:5]
            top_ml = [(self.disease_encoder.classes_[i], probabilities[i]*100, 'ML') 
                     for i in top_indices]
            
            return top_ml
            
        except Exception as e:
            print(f"Error in ML prediction: {e}")
            return []
    
    def _get_excel_matches(self, symptoms_dict):
        """Match selected symptoms to all 774 Excel diseases"""
        disease_scores = {}
        
        # Get selected symptoms
        selected_symptoms = [s.lower() for s, v in symptoms_dict.items() if v == 1]
        
        if not selected_symptoms:
            return []
        
        # Score each disease based on symptom matches
        for disease, data in self.excel_diseases.items():
            disease_symptoms = [s.lower() for s in data.get('symptoms', [])]
            
            if not disease_symptoms:
                continue
            
            # Count matching symptoms with better matching logic
            matches = 0
            match_quality_score = 0
            
            for selected_symptom in selected_symptoms:
                for disease_symptom in disease_symptoms:
                    # Exact match (highest priority)
                    if selected_symptom == disease_symptom:
                        matches += 1
                        match_quality_score += 100
                        break
                    # Check for word-based matches (more intelligent than substring)
                    elif self._symptom_match(selected_symptom, disease_symptom):
                        matches += 1
                        match_quality_score += 80
                        break
                    # Substring match as fallback (lower priority)
                    elif len(selected_symptom) > 4 and (selected_symptom in disease_symptom or disease_symptom in selected_symptom):
                        matches += 1
                        match_quality_score += 40
                        break
            
            if matches > 0:
                # Score considers both match count and match quality
                base_score = (matches / len(selected_symptoms)) * 100
                quality_bonus = match_quality_score / len(selected_symptoms)
                score = (base_score + quality_bonus) / 2
                disease_scores[disease] = score
        
        # Get top matches
        sorted_diseases = sorted(disease_scores.items(), key=lambda x: x[1], reverse=True)
        top_excel = [(disease, score, 'Excel') for disease, score in sorted_diseases[:15]]
        
        return top_excel
    
    def _symptom_match(self, symptom1, symptom2):
        """Intelligent symptom matching with word-level analysis"""
        # Split into words and check for meaningful matches
        words1 = set(symptom1.split())
        words2 = set(symptom2.split())
        
        # Remove common words
        common_words = {'and', 'or', 'the', 'a', 'in', 'of', 'with', 'by', 'to', 'for'}
        words1 = words1 - common_words
        words2 = words2 - common_words
        
        # If they share meaningful words, it's a match
        if len(words1) > 0 and len(words2) > 0:
            overlap = len(words1.intersection(words2))
            if overlap > 0:
                return True
        
        return False
    
    def _combine_predictions(self, ml_preds, excel_preds):
        """Combine ML and Excel predictions with intelligent weighting"""
        # Create combined list
        all_predictions = {}
        
        # Determine if ML predictions are relevant
        # If top ML prediction has very low score, favor Excel matches
        ml_confidence = ml_preds[0][1] if ml_preds else 0
        use_ml_boost = ml_confidence > 10  # Only boost ML if confidence is decent
        
        # Add ML predictions with conditional weighting
        for disease, score, source in ml_preds:
            # Only apply boost if ML confidence is high
            boost_factor = 1.2 if use_ml_boost else 0.8
            all_predictions[disease] = {
                'score': score * boost_factor,
                'source': source,
                'confidence': score
            }
        
        # Add Excel matches - these are from specific symptom matching
        for disease, score, source in excel_preds:
            if disease not in all_predictions:
                all_predictions[disease] = {'score': score, 'source': source, 'confidence': score}
            else:
                # If found in both, boost aggregate score intelligently
                # Prioritize Excel match if ML prediction seems unrelated
                ml_conf = all_predictions[disease]['confidence']
                
                # If ML confidence is low and Excel score is good, favor Excel
                if ml_conf < 20 and score > 50:
                    all_predictions[disease]['score'] = score * 1.1
                    all_predictions[disease]['source'] = 'Excel (Primary)'
                else:
                    # Both models agree - boost significantly
                    all_predictions[disease]['score'] += score * 0.3
                    all_predictions[disease]['source'] = 'ML + Excel'
        
        # Sort by score
        sorted_preds = sorted(all_predictions.items(), 
                             key=lambda x: x[1]['score'], 
                             reverse=True)
        
        if not sorted_preds:
            return None
        
        # Top prediction
        top_disease = sorted_preds[0][0]
        top_score = sorted_preds[0][1]['score']
        
        # Get solutions
        solutions = get_disease_solutions(top_disease)
        
        return {
            'predicted_disease': top_disease,
            'confidence': min(top_score, 100),
            'top_3': [(d, round(s['score'], 2)) for d, s in sorted_preds[:3]],
            'top_10': [(d, round(s['score'], 2)) for d, s in sorted_preds[:10]],
            'coverage': 'All 774 diseases',
            'method': 'ML + Excel Hybrid (Intelligent)',
            'ml_trained_diseases': len(self.disease_encoder.classes_),
            'total_diseases': len(self.excel_diseases),
            'solutions': solutions
        }
    
    def _create_feature_vector(self, symptoms_dict):
        """Create feature vector from symptoms"""
        feature_vector = np.zeros(len(self.feature_names))
        
        for i, feature in enumerate(self.feature_names):
            feature_lower = feature.lower()
            if feature_lower in symptoms_dict:
                feature_vector[i] = symptoms_dict[feature_lower]
            elif feature in symptoms_dict:
                feature_vector[i] = symptoms_dict[feature]
        
        return feature_vector
    
    def _normalize_scores(self, scores):
        """Normalize scores to probabilities"""
        scores = scores.flatten()
        max_score = np.max(scores)
        min_score = np.min(scores)
        
        if max_score == min_score:
            return np.ones_like(scores) / len(scores)
        
        normalized = (scores - min_score) / (max_score - min_score)
        return normalized / np.sum(normalized)
    
    def get_all_symptoms(self):
        """Get all symptoms from models"""
        return self.feature_names
    
    def search_diseases(self, query):
        """Search diseases by name or symptoms"""
        query_lower = query.lower()
        results = []
        
        # Search in disease names
        for disease in self.excel_diseases.keys():
            if query_lower in disease.lower():
                results.append(disease)
        
        # Search in symptoms
        if query_lower in self.excel_symptoms_db:
            results.extend(self.excel_symptoms_db[query_lower])
        
        return list(set(results))[:20]
    
    def get_disease_info(self, disease_name):
        """Get detailed info for a specific disease"""
        disease_name_lower = disease_name.lower().strip()
        
        # Try exact match first
        if disease_name_lower in self.excel_diseases:
            return self.excel_diseases[disease_name_lower]
        
        # Try partial match
        for disease, data in self.excel_diseases.items():
            if disease_name_lower in disease.lower():
                return data
        
        return None


if __name__ == '__main__':
    # Test the enhanced predictor
    from pathlib import Path
    
    project_root = Path(__file__).parent.parent
    models_path = os.path.join(str(project_root), "models", "trained_models.joblib")
    
    print("=" * 70)
    print("ENHANCED DISEASE PREDICTOR TEST")
    print("=" * 70)
    
    predictor = EnhancedDiseasePredictor(models_path)
    
    # Test prediction
    test_symptoms = {s: 0 for s in predictor.get_all_symptoms()}
    test_symptoms['fever'] = 1
    test_symptoms['cough'] = 1
    
    print("\nTest Prediction (Fever + Cough):")
    result = predictor.predict_disease(test_symptoms)
    
    if result:
        print(f"\n✓ Top Disease: {result['predicted_disease']}")
        print(f"  Confidence: {result['confidence']:.2f}%")
        print(f"  Coverage: {result['coverage']}")
        print(f"  Method: {result['method']}")
        print(f"\n  Top 3 Predictions:")
        for i, (disease, score) in enumerate(result['top_3'], 1):
            print(f"    {i}. {disease} ({score:.2f}%)")
        print(f"\n  Available disease database: {result['total_diseases']} diseases")
        print(f"  ML models trained: {result['ml_trained_diseases']} diseases")
