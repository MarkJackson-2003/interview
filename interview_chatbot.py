import os
import json
import re
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
import pymongo
from pymongo import MongoClient
import requests
from flask import Flask, request, jsonify, render_template_string
from flask_cors import CORS
import PyPDF2
from docx import Document
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class ResumeAnalyzer:
    """Extract information from uploaded resumes"""
    
    def __init__(self):
        self.email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
        self.phone_pattern = r'[\+]?[1-9]?[0-9]{7,15}'
        self.skills_keywords = [
            'python', 'javascript', 'java', 'c++', 'react', 'angular', 'vue',
            'nodejs', 'express', 'django', 'flask', 'mongodb', 'mysql', 'postgresql',
            'docker', 'kubernetes', 'aws', 'azure', 'git', 'html', 'css', 'sql'
        ]
    
    def extract_from_pdf(self, file_path: str) -> str:
        """Extract text from PDF file"""
        try:
            with open(file_path, 'rb') as file:
                reader = PyPDF2.PdfReader(file)
                text = ""
                for page in reader.pages:
                    text += page.extract_text()
                return text
        except Exception as e:
            logger.error(f"Error extracting PDF: {e}")
            return ""
    
    def extract_from_docx(self, file_path: str) -> str:
        """Extract text from DOCX file"""
        try:
            doc = Document(file_path)
            text = ""
            for paragraph in doc.paragraphs:
                text += paragraph.text + "\n"
            return text
        except Exception as e:
            logger.error(f"Error extracting DOCX: {e}")
            return ""
    
    def extract_text(self, file_path: str) -> str:
        """Extract text based on file extension"""
        if file_path.endswith('.pdf'):
            return self.extract_from_pdf(file_path)
        elif file_path.endswith('.docx'):
            return self.extract_from_docx(file_path)
        else:
            return ""
    
    def extract_info(self, text: str) -> Dict[str, Any]:
        """Extract structured information from resume text"""
        info = {
            'name': self._extract_name(text),
            'email': self._extract_email(text),
            'phone': self._extract_phone(text),
            'skills': self._extract_skills(text),
            'experience': self._extract_experience(text),
            'education': self._extract_education(text)
        }
        return info
    
    def _extract_name(self, text: str) -> str:
        """Extract candidate name from resume"""
        lines = text.split('\n')
        for line in lines[:5]:  # Check first 5 lines
            line = line.strip()
            if len(line) > 2 and len(line) < 50 and not '@' in line:
                # Simple heuristic: if it's not too long/short and no email
                words = line.split()
                if len(words) >= 2 and all(word.isalpha() for word in words):
                    return line
        return ""
    
    def _extract_email(self, text: str) -> str:
        """Extract email from resume"""
        emails = re.findall(self.email_pattern, text)
        return emails[0] if emails else ""
    
    def _extract_phone(self, text: str) -> str:
        """Extract phone number from resume"""
        phones = re.findall(self.phone_pattern, text)
        return phones[0] if phones else ""
    
    def _extract_skills(self, text: str) -> List[str]:
        """Extract technical skills from resume"""
        text_lower = text.lower()
        found_skills = []
        for skill in self.skills_keywords:
            if skill in text_lower:
                found_skills.append(skill)
        return found_skills
    
    def _extract_experience(self, text: str) -> str:
        """Extract work experience information"""
        experience_section = ""
        lines = text.split('\n')
        in_experience = False
        
        for line in lines:
            line_lower = line.lower()
            if any(keyword in line_lower for keyword in ['experience', 'work', 'employment']):
                in_experience = True
                continue
            elif any(keyword in line_lower for keyword in ['education', 'skills', 'projects']):
                in_experience = False
            elif in_experience:
                experience_section += line + "\n"
        
        return experience_section.strip()
    
    def _extract_education(self, text: str) -> str:
        """Extract education information"""
        education_section = ""
        lines = text.split('\n')
        in_education = False
        
        for line in lines:
            line_lower = line.lower()
            if any(keyword in line_lower for keyword in ['education', 'qualification', 'degree']):
                in_education = True
                continue
            elif any(keyword in line_lower for keyword in ['experience', 'skills', 'projects']):
                in_education = False
            elif in_education:
                education_section += line + "\n"
        
        return education_section.strip()

class DatabaseManager:
    """Handle MongoDB operations"""
    
    def __init__(self, connection_string: str = "mongodb://localhost:27017/"):
        self.client = MongoClient(connection_string)
        self.db = self.client['interview_scheduler']
        self.candidates = self.db['candidates']
        self.interviews = self.db['interviews']
        self.resumes = self.db['resumes']
    
    def create_candidate(self, candidate_data: Dict) -> str:
        """Create a new candidate record"""
        candidate_data['created_at'] = datetime.now()
        candidate_data['updated_at'] = datetime.now()
        result = self.candidates.insert_one(candidate_data)
        return str(result.inserted_id)
    
    def get_candidate(self, candidate_id: str) -> Optional[Dict]:
        """Get candidate by ID"""
        try:
            from bson import ObjectId
            return self.candidates.find_one({"_id": ObjectId(candidate_id)})
        except:
            return None
    
    def get_candidate_by_email(self, email: str) -> Optional[Dict]:
        """Get candidate by email"""
        return self.candidates.find_one({"email": email})
    
    def update_candidate(self, candidate_id: str, update_data: Dict) -> bool:
        """Update candidate information"""
        try:
            from bson import ObjectId
            update_data['updated_at'] = datetime.now()
            result = self.candidates.update_one(
                {"_id": ObjectId(candidate_id)},
                {"$set": update_data}
            )
            return result.modified_count > 0
        except:
            return False
    
    def delete_candidate(self, candidate_id: str) -> bool:
        """Delete candidate record"""
        try:
            from bson import ObjectId
            result = self.candidates.delete_one({"_id": ObjectId(candidate_id)})
            return result.deleted_count > 0
        except:
            return False
    
    def schedule_interview(self, interview_data: Dict) -> str:
        """Schedule a new interview"""
        interview_data['created_at'] = datetime.now()
        interview_data['status'] = 'scheduled'
        result = self.interviews.insert_one(interview_data)
        return str(result.inserted_id)
    
    def get_interviews(self, candidate_id: str = None) -> List[Dict]:
        """Get interviews, optionally filtered by candidate"""
        query = {}
        if candidate_id:
            query['candidate_id'] = candidate_id
        return list(self.interviews.find(query))
    
    def update_interview(self, interview_id: str, update_data: Dict) -> bool:
        """Update interview information"""
        try:
            from bson import ObjectId
            result = self.interviews.update_one(
                {"_id": ObjectId(interview_id)},
                {"$set": update_data}
            )
            return result.modified_count > 0
        except:
            return False
    
    def store_resume(self, resume_data: Dict) -> str:
        """Store resume information"""
        resume_data['uploaded_at'] = datetime.now()
        result = self.resumes.insert_one(resume_data)
        return str(result.inserted_id)

class OllamaClient:
    """Handle communication with Ollama API"""
    
    def __init__(self, base_url: str = "http://localhost:11434"):
        self.base_url = base_url
        self.model = "llama2"  # Default model
    
    def set_model(self, model_name: str):
        """Set the Ollama model to use"""
        self.model = model_name
    
    def generate_response(self, prompt: str, context: str = "") -> str:
        """Generate response using Ollama"""
        try:
            full_prompt = f"Context: {context}\n\nUser: {prompt}\n\nAssistant:"
            
            payload = {
                "model": self.model,
                "prompt": full_prompt,
                "stream": False
            }
            
            response = requests.post(
                f"{self.base_url}/api/generate",
                json=payload,
                timeout=30
            )
            
            if response.status_code == 200:
                return response.json().get('response', 'Sorry, I could not generate a response.')
            else:
                return "Sorry, I'm having trouble connecting to the AI service."
        except Exception as e:
            logger.error(f"Error generating response: {e}")
            return "Sorry, I encountered an error while processing your request."

class InterviewChatBot:
    """Main chatbot class"""
    
    def __init__(self):
        self.db = DatabaseManager()
        self.resume_analyzer = ResumeAnalyzer()
        self.ollama = OllamaClient()
        self.current_candidate = None
        self.conversation_state = "initial"
        self.missing_fields = []
    
    def process_resume(self, file_path: str) -> Dict[str, Any]:
        """Process uploaded resume and extract information"""
        text = self.resume_analyzer.extract_text(file_path)
        if not text:
            return {"error": "Could not extract text from resume"}
        
        extracted_info = self.resume_analyzer.extract_info(text)
        
        # Store resume in database
        resume_data = {
            "original_text": text,
            "extracted_info": extracted_info,
            "file_path": file_path
        }
        resume_id = self.db.store_resume(resume_data)
        
        return {
            "resume_id": resume_id,
            "extracted_info": extracted_info,
            "success": True
        }
    
    def identify_missing_fields(self, candidate_info: Dict) -> List[str]:
        """Identify missing required fields for interview scheduling"""
        required_fields = ['name', 'email', 'phone', 'position', 'preferred_date', 'preferred_time']
        missing = []
        
        for field in required_fields:
            if not candidate_info.get(field):
                missing.append(field)
        
        return missing
    
    def handle_user_input(self, user_input: str, candidate_info: Dict = None) -> Dict[str, Any]:
        """Process user input and generate appropriate response"""
        user_input_lower = user_input.lower()
        
        # Check for interview scheduling intent
        if any(keyword in user_input_lower for keyword in ['schedule', 'interview', 'appointment', 'meeting']):
            return self.handle_interview_scheduling(user_input, candidate_info)
        
        # Check for CRUD operations
        if any(keyword in user_input_lower for keyword in ['update', 'change', 'modify']):
            return self.handle_update_request(user_input, candidate_info)
        
        if any(keyword in user_input_lower for keyword in ['delete', 'remove', 'cancel']):
            return self.handle_delete_request(user_input, candidate_info)
        
        if any(keyword in user_input_lower for keyword in ['show', 'display', 'get', 'find']):
            return self.handle_read_request(user_input, candidate_info)
        
        # Generate contextual response using Ollama
        context = self.build_context(candidate_info)
        response = self.ollama.generate_response(user_input, context)
        
        return {
            "response": response,
            "action": "general_query",
            "success": True
        }
    
    def handle_interview_scheduling(self, user_input: str, candidate_info: Dict) -> Dict[str, Any]:
        """Handle interview scheduling requests"""
        if not candidate_info:
            return {
                "response": "I need your information first. Please upload your resume or provide your details.",
                "action": "request_info",
                "success": False
            }
        
        missing_fields = self.identify_missing_fields(candidate_info)
        
        if missing_fields:
            missing_str = ", ".join(missing_fields)
            return {
                "response": f"I need some additional information to schedule your interview. Please provide: {missing_str}",
                "action": "request_missing_info",
                "missing_fields": missing_fields,
                "success": False
            }
        
        # Schedule the interview
        interview_data = {
            "candidate_id": candidate_info.get('_id'),
            "candidate_name": candidate_info.get('name'),
            "candidate_email": candidate_info.get('email'),
            "position": candidate_info.get('position'),
            "scheduled_date": candidate_info.get('preferred_date'),
            "scheduled_time": candidate_info.get('preferred_time'),
            "interview_type": candidate_info.get('interview_type', 'technical'),
            "status": "scheduled"
        }
        
        interview_id = self.db.schedule_interview(interview_data)
        
        return {
            "response": f"Great! Your interview has been scheduled for {candidate_info.get('preferred_date')} at {candidate_info.get('preferred_time')}. Interview ID: {interview_id}",
            "action": "interview_scheduled",
            "interview_id": interview_id,
            "success": True
        }
    
    def handle_update_request(self, user_input: str, candidate_info: Dict) -> Dict[str, Any]:
        """Handle update requests"""
        if not candidate_info or not candidate_info.get('_id'):
            return {
                "response": "I need to identify you first. Please provide your email or candidate ID.",
                "action": "request_identification",
                "success": False
            }
        
        # Simple update parsing (in real implementation, use NLP)
        update_data = self.parse_update_request(user_input)
        
        if update_data:
            success = self.db.update_candidate(candidate_info['_id'], update_data)
            if success:
                return {
                    "response": f"Your information has been updated successfully: {', '.join(update_data.keys())}",
                    "action": "update_success",
                    "success": True
                }
        
        return {
            "response": "I couldn't understand what you'd like to update. Please be more specific.",
            "action": "clarify_update",
            "success": False
        }
    
    def handle_delete_request(self, user_input: str, candidate_info: Dict) -> Dict[str, Any]:
        """Handle delete requests"""
        if not candidate_info or not candidate_info.get('_id'):
            return {
                "response": "I need to identify you first. Please provide your email or candidate ID.",
                "action": "request_identification",
                "success": False
            }
        
        if 'confirm' in user_input.lower():
            success = self.db.delete_candidate(candidate_info['_id'])
            if success:
                return {
                    "response": "Your profile has been deleted successfully.",
                    "action": "delete_success",
                    "success": True
                }
        
        return {
            "response": "Are you sure you want to delete your profile? Please type 'confirm delete' to proceed.",
            "action": "confirm_delete",
            "success": False
        }
    
    def handle_read_request(self, user_input: str, candidate_info: Dict) -> Dict[str, Any]:
        """Handle read/display requests"""
        if 'interview' in user_input.lower():
            interviews = self.db.get_interviews(candidate_info.get('_id') if candidate_info else None)
            if interviews:
                interview_list = []
                for interview in interviews:
                    interview_list.append(f"Interview ID: {interview['_id']}, Date: {interview.get('scheduled_date', 'TBD')}, Status: {interview.get('status', 'scheduled')}")
                
                return {
                    "response": f"Here are your interviews:\n" + "\n".join(interview_list),
                    "action": "show_interviews",
                    "interviews": interviews,
                    "success": True
                }
            else:
                return {
                    "response": "No interviews found.",
                    "action": "no_interviews",
                    "success": True
                }
        
        if candidate_info:
            profile_info = f"""
            Name: {candidate_info.get('name', 'Not provided')}
            Email: {candidate_info.get('email', 'Not provided')}
            Phone: {candidate_info.get('phone', 'Not provided')}
            Skills: {', '.join(candidate_info.get('skills', []))}
            Position: {candidate_info.get('position', 'Not specified')}
            """
            
            return {
                "response": f"Here's your profile information:{profile_info}",
                "action": "show_profile",
                "success": True
            }
        
        return {
            "response": "I need your information first. Please upload your resume or provide your details.",
            "action": "request_info",
            "success": False
        }
    
    def parse_update_request(self, user_input: str) -> Dict[str, Any]:
        """Parse update request from user input"""
        update_data = {}
        
        # Simple pattern matching (in real implementation, use NLP)
        if 'email' in user_input.lower():
            email_match = re.search(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b', user_input)
            if email_match:
                update_data['email'] = email_match.group()
        
        if 'phone' in user_input.lower():
            phone_match = re.search(r'[\+]?[1-9]?[0-9]{7,15}', user_input)
            if phone_match:
                update_data['phone'] = phone_match.group()
        
        return update_data
    
    def build_context(self, candidate_info: Dict) -> str:
        """Build context for AI responses"""
        context = "You are an interview scheduling assistant. "
        
        if candidate_info:
            context += f"You are currently helping {candidate_info.get('name', 'a candidate')} "
            context += f"with email {candidate_info.get('email', 'unknown')}. "
            
            if candidate_info.get('skills'):
                context += f"Their skills include: {', '.join(candidate_info.get('skills', []))}. "
        
        context += "You can help with scheduling interviews, updating candidate information, and answering questions about the interview process."
        
        return context

# Flask App
app = Flask(__name__)
CORS(app)

# Initialize chatbot
chatbot = InterviewChatBot()

# HTML Template
HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Interview Scheduling Chat Bot</title>
    <style>
        body {
            font-family: Arial, sans-serif;
            max-width: 800px;
            margin: 0 auto;
            padding: 20px;
            background-color: #f5f5f5;
        }
        .chat-container {
            background: white;
            border-radius: 10px;
            padding: 20px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
        }
        .chat-messages {
            height: 400px;
            overflow-y: auto;
            border: 1px solid #ddd;
            padding: 10px;
            margin-bottom: 20px;
            background-color: #fafafa;
        }
        .message {
            margin: 10px 0;
            padding: 10px;
            border-radius: 5px;
        }
        .user-message {
            background-color: #007bff;
            color: white;
            margin-left: 20%;
        }
        .bot-message {
            background-color: #e9ecef;
            color: #333;
            margin-right: 20%;
        }
        .input-area {
            display: flex;
            gap: 10px;
        }
        .input-area input {
            flex: 1;
            padding: 10px;
            border: 1px solid #ddd;
            border-radius: 5px;
        }
        .input-area button {
            padding: 10px 20px;
            background-color: #007bff;
            color: white;
            border: none;
            border-radius: 5px;
            cursor: pointer;
        }
        .file-upload {
            margin: 10px 0;
        }
        .file-upload input {
            margin-right: 10px;
        }
        .status {
            margin: 10px 0;
            padding: 10px;
            border-radius: 5px;
            display: none;
        }
        .status.success {
            background-color: #d4edda;
            color: #155724;
        }
        .status.error {
            background-color: #f8d7da;
            color: #721c24;
        }
    </style>
</head>
<body>
    <div class="chat-container">
        <h1>Interview Scheduling Chat Bot</h1>
        
        <div class="file-upload">
            <input type="file" id="resumeFile" accept=".pdf,.docx" />
            <button onclick="uploadResume()">Upload Resume</button>
        </div>
        
        <div id="status" class="status"></div>
        
        <div id="chatMessages" class="chat-messages">
            <div class="message bot-message">
                Hello! I'm your interview scheduling assistant. You can upload your resume or start chatting with me about scheduling an interview.
            </div>
        </div>
        
        <div class="input-area">
            <input type="text" id="userInput" placeholder="Type your message..." onkeypress="handleKeyPress(event)" />
            <button onclick="sendMessage()">Send</button>
        </div>
    </div>

    <script>
        let currentCandidate = null;
        
        function addMessage(message, isUser = false) {
            const messagesDiv = document.getElementById('chatMessages');
            const messageDiv = document.createElement('div');
            messageDiv.className = `message ${isUser ? 'user-message' : 'bot-message'}`;
            messageDiv.textContent = message;
            messagesDiv.appendChild(messageDiv);
            messagesDiv.scrollTop = messagesDiv.scrollHeight;
        }
        
        function showStatus(message, isSuccess = true) {
            const statusDiv = document.getElementById('status');
            statusDiv.textContent = message;
            statusDiv.className = `status ${isSuccess ? 'success' : 'error'}`;
            statusDiv.style.display = 'block';
            
            setTimeout(() => {
                statusDiv.style.display = 'none';
            }, 5000);
        }
        
        function handleKeyPress(event) {
            if (event.key === 'Enter') {
                sendMessage();
            }
        }
        
        async function sendMessage() {
            const input = document.getElementById('userInput');
            const message = input.value.trim();
            
            if (!message) return;
            
            addMessage(message, true);
            input.value = '';
            
            try {
                const response = await fetch('/chat', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                    },
                    body: JSON.stringify({
                        message: message,
                        candidate_info: currentCandidate
                    })
                });
                
                const data = await response.json();
                
                if (data.success) {
                    addMessage(data.response);
                    if (data.candidate_info) {
                        currentCandidate = data.candidate_info;
                    }
                } else {
                    addMessage(data.response || 'Sorry, I encountered an error.');
                }
            } catch (error) {
                addMessage('Sorry, I encountered an error while processing your request.');
            }
        }
        
        async function uploadResume() {
            const fileInput = document.getElementById('resumeFile');
            const file = fileInput.files[0];
            
            if (!file) {
                showStatus('Please select a file first.', false);
                return;
            }
            
            const formData = new FormData();
            formData.append('resume', file);
            
            try {
                showStatus('Uploading and processing resume...');
                
                const response = await fetch('/upload-resume', {
                    method: 'POST',
                    body: formData
                });
                
                const data = await response.json();
                
                if (data.success) {
                    showStatus('Resume uploaded and processed successfully!');
                    addMessage(`Resume processed successfully! I found the following information:
Name: ${data.extracted_info.name || 'Not found'}
Email: ${data.extracted_info.email || 'Not found'}
Phone: ${data.extracted_info.phone || 'Not found'}
Skills: ${data.extracted_info.skills ? data.extracted_info.skills.join(', ') : 'Not found'}

Would you like to schedule an interview?`);
                    
                    currentCandidate = data.candidate_info;
                } else {
                    showStatus(data.error || 'Failed to process resume.', false);
                }
            } catch (error) {
                showStatus('Error uploading resume.', false);
            }
        }
    </script>
</body>
</html>
"""

@app.route('/')
def index():
    return render_template_string(HTML_TEMPLATE)

@app.route('/upload-resume', methods=['POST'])
def upload_resume():
    try:
        if 'resume' not in request.files:
            return jsonify({"error": "No file uploaded", "success": False})
        
        file = request.files['resume']
        if file.filename == '':
            return jsonify({"error": "No file selected", "success": False})
        
        # Save file temporarily
        file_path = f"temp_{file.filename}"
        file.save(file_path)
        
        # Process resume
        result = chatbot.process_resume(file_path)
        
        # Clean up temp file
        os.remove(file_path)
        
        if result.get('success'):
            # Create or update candidate record
            extracted_info = result['extracted_info']
            
            # Check if candidate exists
            existing_candidate = None
            if extracted_info.get('email'):
                existing_candidate = chatbot.db.get_candidate_by_email(extracted_info['email'])
            
            if existing_candidate:
                # Update existing candidate
                chatbot.db.update_candidate(str(existing_candidate['_id']), extracted_info)
                candidate_info = chatbot.db.get_candidate(str(existing_candidate['_id']))
            else:
                # Create new candidate
                candidate_id = chatbot.db.create_candidate(extracted_info)
                candidate_info = chatbot.db.get_candidate(candidate_id)
            
            return jsonify({
                "success": True,
                "extracted_info": extracted_info,
                "candidate_info": candidate_info,
                "resume_id": result['resume_id']
            })
        else:
            return jsonify(result)
    
    except Exception as e:
        logger.error(f"Error processing resume: {e}")
        return jsonify({"error": "Internal server error", "success": False})

@app.route('/chat', methods=['POST'])
def chat():
    try:
        data = request.get_json()
        message = data.get('message', '')
        candidate_info = data.get('candidate_info')
        
        if not message:
            return jsonify({"error": "No message provided", "success": False})
        
        # Process user input
        result = chatbot.handle_user_input(message, candidate_info)
        
        # Update candidate info if needed
        if candidate_info and result.get('action') == 'update_success':
            updated_candidate = chatbot.db.get_candidate(candidate_info['_id'])
            result['candidate_info'] = updated_candidate
        
        return jsonify(result)
    
    except Exception as e:
        logger.error(f"Error in chat: {e}")
        return jsonify({"error": "Internal server error", "success": False})

@app.route('/api/candidates', methods=['GET'])
def get_candidates():
    try:
        candidates = list(chatbot.db.candidates.find())
        # Convert ObjectId to string for JSON serialization
        for candidate in candidates:
            candidate['_id'] = str(candidate['_id'])
        return jsonify({"candidates": candidates, "success": True})
    except Exception as e:
        logger.error(f"Error getting candidates: {e}")
        return jsonify({"error": "Internal server error", "success": False})

@app.route('/api/interviews', methods=['GET'])
def get_interviews():
    try:
        interviews = list(chatbot.db.interviews.find())
        # Convert ObjectId to string for JSON serialization
        for interview in interviews:
            interview['_id'] = str(interview['_id'])
        return jsonify({"interviews": interviews, "success": True})
    except Exception as e:
        logger.error(f"Error getting interviews: {e}")
        return jsonify({"error": "Internal server error", "success": False})
@app.route('/api/interviews/<interview_id>', methods=['GET'])
def get_interview(interview_id):
    try:
        from bson import ObjectId
        interview = chatbot.db.interviews.find_one({"_id": ObjectId(interview_id)})
        if interview:
            interview['_id'] = str(interview['_id'])
            return jsonify({"interview": interview, "success": True})
        else:
            return jsonify({"error": "Interview not found", "success": False})
    except Exception as e:
        logger.error(f"Error getting interview: {e}")
        return jsonify({"error": "Internal server error", "success": False})

@app.route('/api/interviews/<interview_id>', methods=['PUT'])
def update_interview(interview_id):
    try:
        from bson import ObjectId
        data = request.get_json()
        if not data:
            return jsonify({"error": "No data provided", "success": False})
        
        success = chatbot.db.update_interview(interview_id, data)
        if success:
            return jsonify({"success": True})
        else:
            return jsonify({"error": "Failed to update interview", "success": False})
    except Exception as e:
        logger.error(f"Error updating interview: {e}")
        return jsonify({"error": "Internal server error", "success": False})

@app.route('/api/candidates/<candidate_id>', methods=['DELETE'])
def delete_candidate(candidate_id):
    try:
        from bson import ObjectId
        success = chatbot.db.delete_candidate(candidate_id)
        if success:
            return jsonify({"success": True})
        else:
            return jsonify({"error": "Failed to delete candidate", "success": False})
    except Exception as e:
        logger.error(f"Error deleting candidate: {e}")
        return jsonify({"error": "Internal server error", "success": False})

