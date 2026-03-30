"""
Supabase integration utilities for AI Healthcare Assistant
Handles database operations and authentication
"""

import os
from typing import Optional, Dict, List
from supabase import create_client, Client
from datetime import datetime


class SupabaseManager:
    """Manager class for Supabase operations"""
    
    def __init__(self):
        """Initialize Supabase client"""
        self.supabase_url = os.environ.get('SUPABASE_URL', '')
        self.supabase_key = os.environ.get('SUPABASE_KEY', '')
        self.service_role_key = os.environ.get('SUPABASE_SERVICE_ROLE_KEY', '')
        self.client: Optional[Client] = None
        self.admin_client: Optional[Client] = None
        
        if self.supabase_url and self.supabase_key:
            try:
                self.client = create_client(self.supabase_url, self.supabase_key)
                print("✓ Supabase client initialized")
            except Exception as e:
                print(f"✗ Error initializing Supabase client: {e}")
        
        if self.supabase_url and self.service_role_key:
            try:
                self.admin_client = create_client(self.supabase_url, self.service_role_key)
                print("✓ Supabase admin client initialized")
            except Exception as e:
                print(f"✗ Error initializing Supabase admin client: {e}")
    
    def is_configured(self) -> bool:
        """Check if Supabase is properly configured"""
        return self.client is not None
    
    # ============ CONTACT FORMS ============
    
    def save_contact_form(self, email: str, subject: str, message: str, 
                         ip_address: str = '', user_agent: str = '') -> Dict:
        """Save contact form submission to database"""
        if not self.client:
            return {'success': False, 'error': 'Supabase not configured'}
        
        try:
            data = {
                'email': email,
                'subject': subject,
                'message': message,
                'created_at': datetime.now().isoformat(),
                'ip_address': ip_address,
                'user_agent': user_agent,
                'status': 'received'
            }
            
            response = self.client.table('contact_forms').insert(data).execute()
            
            if response.data:
                return {
                    'success': True,
                    'id': response.data[0].get('id'),
                    'message': 'Contact form saved successfully'
                }
            else:
                return {'success': False, 'error': 'Failed to save contact form'}
                
        except Exception as e:
            print(f"Error saving contact form: {e}")
            return {'success': False, 'error': str(e)}
    
    def get_contact_forms(self, limit: int = 100, offset: int = 0) -> Dict:
        """Get all contact form submissions"""
        if not self.admin_client:
            return {'success': False, 'error': 'Admin client not configured'}
        
        try:
            response = self.admin_client.table('contact_forms')\
                .select('*')\
                .order('created_at', desc=True)\
                .range(offset, offset + limit - 1)\
                .execute()
            
            return {
                'success': True,
                'data': response.data,
                'count': len(response.data)
            }
            
        except Exception as e:
            print(f"Error retrieving contact forms: {e}")
            return {'success': False, 'error': str(e)}
    
    def get_contact_form_by_id(self, form_id: int) -> Dict:
        """Get a specific contact form by ID"""
        if not self.client:
            return {'success': False, 'error': 'Supabase not configured'}
        
        try:
            response = self.client.table('contact_forms')\
                .select('*')\
                .eq('id', form_id)\
                .execute()
            
            if response.data:
                return {
                    'success': True,
                    'data': response.data[0]
                }
            else:
                return {'success': False, 'error': 'Contact form not found'}
                
        except Exception as e:
            print(f"Error retrieving contact form: {e}")
            return {'success': False, 'error': str(e)}
    
    def update_contact_form_status(self, form_id: int, status: str, 
                                   admin_notes: str = '') -> Dict:
        """Update contact form status"""
        if not self.admin_client:
            return {'success': False, 'error': 'Admin client not configured'}
        
        try:
            update_data = {
                'status': status,
                'admin_notes': admin_notes
            }
            
            response = self.admin_client.table('contact_forms')\
                .update(update_data)\
                .eq('id', form_id)\
                .execute()
            
            if response.data:
                return {
                    'success': True,
                    'message': f'Contact form {form_id} updated to {status}'
                }
            else:
                return {'success': False, 'error': 'Failed to update contact form'}
                
        except Exception as e:
            print(f"Error updating contact form: {e}")
            return {'success': False, 'error': str(e)}
    
    def mark_response_sent(self, form_id: int) -> Dict:
        """Mark contact form as response sent"""
        if not self.admin_client:
            return {'success': False, 'error': 'Admin client not configured'}
        
        try:
            response = self.admin_client.table('contact_forms')\
                .update({'response_sent': True})\
                .eq('id', form_id)\
                .execute()
            
            if response.data:
                return {'success': True}
            else:
                return {'success': False, 'error': 'Failed to update form'}
                
        except Exception as e:
            print(f"Error marking response sent: {e}")
            return {'success': False, 'error': str(e)}
    
    # ============ STATISTICS ============
    
    def get_contact_stats(self) -> Dict:
        """Get statistics about contact forms"""
        if not self.admin_client:
            return {'success': False, 'error': 'Admin client not configured'}
        
        try:
            # Total submissions
            total_response = self.admin_client.table('contact_forms')\
                .select('id')\
                .execute()
            total = len(total_response.data) if total_response.data else 0
            
            # Responded
            responded_response = self.admin_client.table('contact_forms')\
                .select('id')\
                .eq('response_sent', True)\
                .execute()
            responded = len(responded_response.data) if responded_response.data else 0
            
            # Pending
            pending = total - responded
            
            return {
                'success': True,
                'total_submissions': total,
                'responded': responded,
                'pending': pending,
                'response_rate': round((responded / total * 100) if total > 0 else 0, 2)
            }
            
        except Exception as e:
            print(f"Error getting contact stats: {e}")
            return {'success': False, 'error': str(e)}
    
    # ============ PREDICTIONS ============
    
    def save_prediction(self, email: str, fullname: str, age: int = None, 
                       disease: str = '', confidence: float = 0.0, 
                       risk_level: str = '', risk_score: int = 0,
                       duration: str = '', symptoms: List[str] = None,
                       previous_diseases: List[str] = None, profile_name: str = '') -> Dict:
        """Save a disease prediction to Supabase"""
        if not self.client:
            return {'success': False, 'error': 'Supabase not configured'}
        
        try:
            prediction_data = {
                'email': email,
                'fullname': fullname,
                'profile_name': profile_name if profile_name else 'Default',
                'age': age,
                'predicted_disease': disease,
                'confidence': confidence,
                'risk_level': risk_level,
                'risk_score': risk_score,
                'symptom_duration': duration,
                'symptoms': symptoms if symptoms else [],
                'previous_diseases': previous_diseases if previous_diseases else [],
                'created_at': datetime.now().isoformat(),
                'status': 'completed'
            }
            
            response = self.client.table('predictions').insert(prediction_data).execute()
            
            if response.data:
                return {
                    'success': True,
                    'id': response.data[0].get('id'),
                    'message': 'Prediction saved successfully'
                }
            else:
                return {'success': False, 'error': 'Failed to save prediction'}
                
        except Exception as e:
            print(f"Error saving prediction: {e}")
            return {'success': False, 'error': str(e)}
    
    def get_user_predictions(self, email: str, limit: int = 50, offset: int = 0) -> Dict:
        """Get all predictions for a specific user"""
        if not self.client:
            return {'success': False, 'error': 'Supabase not configured'}
        
        try:
            print(f"\n  GET_USER_PREDICTIONS called:")
            print(f"    Email: {email}")
            print(f"    Limit: {limit}, Offset: {offset}")
            
            response = self.client.table('predictions')\
                .select('*')\
                .eq('email', email)\
                .order('created_at', desc=True)\
                .range(offset, offset + limit - 1)\
                .execute()
            
            print(f"    Supabase response data count: {len(response.data) if response.data else 0}")
            if response.data:
                print(f"    First prediction: {response.data[0]}")
            
            return {
                'success': True,
                'data': response.data if response.data else [],
                'count': len(response.data) if response.data else 0
            }
            
        except Exception as e:
            print(f"    Error retrieving predictions: {e}")
            import traceback
            traceback.print_exc()
            return {'success': False, 'error': str(e)}
    
    def get_prediction_by_id(self, prediction_id: int) -> Dict:
        """Get a specific prediction by ID"""
        if not self.client:
            return {'success': False, 'error': 'Supabase not configured'}
        
        try:
            response = self.client.table('predictions')\
                .select('*')\
                .eq('id', prediction_id)\
                .execute()
            
            if response.data:
                return {
                    'success': True,
                    'data': response.data[0]
                }
            else:
                return {'success': False, 'error': 'Prediction not found'}
                
        except Exception as e:
            print(f"Error retrieving prediction: {e}")
            return {'success': False, 'error': str(e)}
    
    def update_prediction(self, prediction_id: int, notes: str = '', 
                         doctor_verified: bool = False) -> Dict:
        """Update a prediction with additional notes or verification"""
        if not self.client:
            return {'success': False, 'error': 'Supabase not configured'}
        
        try:
            update_data = {
                'notes': notes,
                'doctor_verified': doctor_verified,
                'updated_at': datetime.now().isoformat()
            }
            
            response = self.client.table('predictions')\
                .update(update_data)\
                .eq('id', prediction_id)\
                .execute()
            
            if response.data:
                return {
                    'success': True,
                    'message': 'Prediction updated successfully'
                }
            else:
                return {'success': False, 'error': 'Failed to update prediction'}
                
        except Exception as e:
            print(f"Error updating prediction: {e}")
            return {'success': False, 'error': str(e)}
    
    def delete_prediction(self, prediction_id: int) -> Dict:
        """Delete a prediction"""
        if not self.admin_client:
            return {'success': False, 'error': 'Admin client not configured'}
        
        try:
            response = self.admin_client.table('predictions')\
                .delete()\
                .eq('id', prediction_id)\
                .execute()
            
            return {
                'success': True,
                'message': 'Prediction deleted successfully'
            }
            
        except Exception as e:
            print(f"Error deleting prediction: {e}")
            return {'success': False, 'error': str(e)}
    
    def get_prediction_statistics(self, email: str = None) -> Dict:
        """Get statistics about predictions"""
        if not self.client:
            return {'success': False, 'error': 'Supabase not configured'}
        
        try:
            # Get all predictions or filter by user
            if email:
                response = self.client.table('predictions')\
                    .select('*')\
                    .eq('email', email)\
                    .execute()
            else:
                response = self.client.table('predictions')\
                    .select('*')\
                    .execute()
            
            predictions = response.data if response.data else []
            
            if not predictions:
                return {
                    'success': True,
                    'total_predictions': 0,
                    'average_confidence': 0,
                    'most_common_disease': None,
                    'data': []
                }
            
            # Calculate statistics
            total = len(predictions)
            avg_confidence = sum(p.get('confidence', 0) for p in predictions) / total
            
            # Find most common disease
            disease_counts = {}
            for p in predictions:
                disease = p.get('predicted_disease', 'Unknown')
                disease_counts[disease] = disease_counts.get(disease, 0) + 1
            
            most_common = max(disease_counts.items(), key=lambda x: x[1])[0] if disease_counts else None
            
            return {
                'success': True,
                'total_predictions': total,
                'average_confidence': round(avg_confidence, 2),
                'most_common_disease': most_common,
                'data': predictions
            }
            
        except Exception as e:
            print(f"Error getting prediction statistics: {e}")
            return {'success': False, 'error': str(e)}
    
    # ============ USER AUTHENTICATION ============
    
    def create_user(self, email: str, fullname: str, password_hash: str, user_id: str = '') -> Dict:
        """Create a new user account"""
        if not self.client:
            return {'success': False, 'error': 'Supabase not configured'}
        
        try:
            user_data = {
                'email': email,
                'fullname': fullname,
                'password_hash': password_hash,
                'user_id': user_id,
                'created_at': datetime.now().isoformat(),
                'last_login': None,
                'is_active': True,
                'profiles': []
            }
            
            response = self.client.table('users').insert(user_data).execute()
            
            if response.data:
                return {
                    'success': True,
                    'user': response.data[0],
                    'message': 'User created successfully'
                }
            else:
                return {'success': False, 'error': 'Failed to create user'}
                
        except Exception as e:
            print(f"Error creating user: {e}")
            return {'success': False, 'error': str(e)}
    
    def get_user_by_email(self, email: str) -> Dict:
        """Get user by email"""
        if not self.client:
            return {'success': False, 'error': 'Supabase not configured'}
        
        try:
            response = self.client.table('users')\
                .select('*')\
                .eq('email', email)\
                .execute()
            
            if response.data and len(response.data) > 0:
                return {
                    'success': True,
                    'user': response.data[0]
                }
            else:
                return {'success': False, 'error': 'User not found'}
                
        except Exception as e:
            print(f"Error getting user: {e}")
            return {'success': False, 'error': str(e)}
    
    def get_user_by_id(self, user_id: str) -> Dict:
        """Get user by user ID"""
        if not self.client:
            return {'success': False, 'error': 'Supabase not configured'}
        
        try:
            response = self.client.table('users')\
                .select('*')\
                .eq('user_id', user_id)\
                .execute()
            
            if response.data and len(response.data) > 0:
                return {
                    'success': True,
                    'user': response.data[0]
                }
            else:
                return {'success': False, 'error': 'User not found'}
                
        except Exception as e:
            print(f"Error getting user: {e}")
            return {'success': False, 'error': str(e)}
    
    def verify_user_password(self, email: str, password_hash: str) -> Dict:
        """Verify user password"""
        if not self.client:
            return {'success': False, 'error': 'Supabase not configured'}
        
        try:
            response = self.client.table('users')\
                .select('*')\
                .eq('email', email)\
                .execute()
            
            if response.data and len(response.data) > 0:
                user = response.data[0]
                if user['password_hash'] == password_hash and user.get('is_active', True):
                    return {
                        'success': True,
                        'user': user,
                        'message': 'Password verified'
                    }
                else:
                    return {'success': False, 'error': 'Invalid password or user inactive'}
            else:
                return {'success': False, 'error': 'User not found'}
                
        except Exception as e:
            print(f"Error verifying password: {e}")
            return {'success': False, 'error': str(e)}
    
    def update_user_last_login(self, email: str) -> Dict:
        """Update last login timestamp for user"""
        if not self.client:
            return {'success': False, 'error': 'Supabase not configured'}
        
        try:
            response = self.client.table('users')\
                .update({'last_login': datetime.now().isoformat()})\
                .eq('email', email)\
                .execute()
            
            return {
                'success': True,
                'message': 'Last login updated'
            }
                
        except Exception as e:
            print(f"Error updating last login: {e}")
            return {'success': False, 'error': str(e)}
    
    def check_email_exists(self, email: str) -> Dict:
        """Check if email already exists"""
        if not self.client:
            return {'success': False, 'error': 'Supabase not configured'}
        
        try:
            response = self.client.table('users')\
                .select('id')\
                .eq('email', email)\
                .execute()
            
            if response.data and len(response.data) > 0:
                return {'success': True, 'exists': True}
            else:
                return {'success': True, 'exists': False}
                
        except Exception as e:
            print(f"Error checking email: {e}")
            return {'success': False, 'error': str(e)}
    
    def get_all_users(self, limit: int = 100, offset: int = 0) -> Dict:
        """Get all users (admin only)"""
        if not self.admin_client:
            return {'success': False, 'error': 'Admin client not configured'}
        
        try:
            response = self.admin_client.table('users')\
                .select('*')\
                .order('created_at', desc=True)\
                .range(offset, offset + limit - 1)\
                .execute()
            
            return {
                'success': True,
                'data': response.data if response.data else [],
                'count': len(response.data) if response.data else 0
            }
                
        except Exception as e:
            print(f"Error getting users: {e}")
            return {'success': False, 'error': str(e)}
    
    # ============ USER PROFILES ============
    
    def save_profile(self, email: str, profile_name: str, age: int = None, 
                    previous_diseases: List[str] = None, user_id: str = '') -> Dict:
        """Save a user health profile to Supabase"""
        if not self.client:
            return {'success': False, 'error': 'Supabase not configured'}
        
        try:
            profile_data = {
                'email': email,
                'user_id': user_id if user_id else '',
                'profile_name': profile_name,
                'age': age,
                'previous_diseases': previous_diseases if previous_diseases else [],
                'created_at': datetime.now().isoformat(),
                'updated_at': datetime.now().isoformat(),
                'status': 'active'
            }
            
            # Try to upsert (update if exists, insert if not)
            response = self.client.table('profiles').upsert(profile_data).execute()
            
            if response.data:
                return {
                    'success': True,
                    'id': response.data[0].get('id'),
                    'message': 'Profile saved successfully'
                }
            else:
                return {'success': False, 'error': 'Failed to save profile'}
                
        except Exception as e:
            print(f"Error saving profile: {e}")
            return {'success': False, 'error': str(e)}
    
    def get_user_profiles(self, email: str) -> Dict:
        """Get all profiles for a specific user"""
        if not self.client:
            return {'success': False, 'error': 'Supabase not configured'}
        
        try:
            response = self.client.table('profiles')\
                .select('*')\
                .eq('email', email)\
                .eq('status', 'active')\
                .order('created_at', desc=True)\
                .execute()
            
            return {
                'success': True,
                'data': response.data if response.data else [],
                'count': len(response.data) if response.data else 0
            }
            
        except Exception as e:
            print(f"Error retrieving profiles: {e}")
            return {'success': False, 'error': str(e)}
    
    def get_profile(self, email: str, profile_name: str) -> Dict:
        """Get a specific profile by email and name"""
        if not self.client:
            return {'success': False, 'error': 'Supabase not configured'}
        
        try:
            response = self.client.table('profiles')\
                .select('*')\
                .eq('email', email)\
                .eq('profile_name', profile_name)\
                .execute()
            
            if response.data:
                return {
                    'success': True,
                    'data': response.data[0]
                }
            else:
                return {'success': False, 'error': 'Profile not found'}
                
        except Exception as e:
            print(f"Error retrieving profile: {e}")
            return {'success': False, 'error': str(e)}
    
    def update_profile(self, email: str, profile_name: str, age: int = None,
                      previous_diseases: List[str] = None) -> Dict:
        """Update an existing profile"""
        if not self.client:
            return {'success': False, 'error': 'Supabase not configured'}
        
        try:
            update_data = {
                'age': age,
                'previous_diseases': previous_diseases if previous_diseases else [],
                'updated_at': datetime.now().isoformat()
            }
            
            response = self.client.table('profiles')\
                .update(update_data)\
                .eq('email', email)\
                .eq('profile_name', profile_name)\
                .execute()
            
            if response.data:
                return {
                    'success': True,
                    'message': 'Profile updated successfully'
                }
            else:
                return {'success': False, 'error': 'Failed to update profile'}
                
        except Exception as e:
            print(f"Error updating profile: {e}")
            return {'success': False, 'error': str(e)}
    
    def delete_profile(self, email: str, profile_name: str) -> Dict:
        """Delete a profile (soft delete by marking as inactive)"""
        if not self.client:
            return {'success': False, 'error': 'Supabase not configured'}
        
        try:
            response = self.client.table('profiles')\
                .update({'status': 'deleted', 'updated_at': datetime.now().isoformat()})\
                .eq('email', email)\
                .eq('profile_name', profile_name)\
                .execute()
            
            if response.data:
                return {
                    'success': True,
                    'message': 'Profile deleted successfully'
                }
            else:
                return {'success': False, 'error': 'Failed to delete profile'}
                
        except Exception as e:
            print(f"Error deleting profile: {e}")
            return {'success': False, 'error': str(e)}


# Global instance
_supabase_manager: Optional[SupabaseManager] = None


def get_supabase_manager() -> SupabaseManager:
    """Get or create Supabase manager instance"""
    global _supabase_manager
    if _supabase_manager is None:
        _supabase_manager = SupabaseManager()
    return _supabase_manager
