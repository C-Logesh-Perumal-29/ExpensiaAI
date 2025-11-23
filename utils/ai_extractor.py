"""
AI Extractor - Handles Ollama integration for text extraction and categorization
"""

import requests
import base64
import json
from PIL import Image
import io
from datetime import datetime
from requests.exceptions import Timeout, ConnectionError, RequestException
import logging

logger = logging.getLogger(__name__)

class AIExtractor:
    def __init__(self):
        self.ollama_url = "http://localhost:11434/api/generate"
        self.model = "qwen3-vl:235b-cloud"
        self.timeout = 120  # Increased timeout to 120 seconds for large models
        
    def extract_and_categorize(self, filepath, user_id):
        """
        Extract text and categorize expense from bill image/PDF
        Returns dict with: text, amount, category, merchant, date
        """
        try:
            # Read file and convert to base64
            if filepath.lower().endswith('.pdf'):
                # For PDF, we'll need to handle it differently
                # For now, treat as image placeholder
                with open(filepath, 'rb') as f:
                    file_data = f.read()
                    file_base64 = base64.b64encode(file_data).decode('utf-8')
            else:
                # Image file
                with open(filepath, 'rb') as f:
                    file_data = f.read()
                    file_base64 = base64.b64encode(file_data).decode('utf-8')
            
            # Prepare prompt for Ollama
            prompt = """Analyze this bill/receipt image and extract the following information in JSON format:
{
    "amount": <total amount as number>,
    "merchant": "<merchant/store name>",
    "date": "<date in YYYY-MM-DD format>",
    "category": "<one of: Groceries, Food & Dining, Snacks & Beverages, Utilities & Bills, Household & Maintenance, Personal Care & Health, Clothing & Accessories, Travel & Transportation, Electronics & Gadgets, Entertainment & Leisure, Education & Office, Finance & Insurance, Gifts & Donations, Miscellaneous>",
    "items": [
        {
            "name": "<item name>",
            "amount": <item amount>,
            "category": "<one of: Groceries, Food & Dining, Snacks & Beverages, Utilities & Bills, Household & Maintenance, Personal Care & Health, Clothing & Accessories, Travel & Transportation, Electronics & Gadgets, Entertainment & Leisure, Education & Office, Finance & Insurance, Gifts & Donations, Miscellaneous>"
        }
    ],
    "text": "<all extracted text from the bill>"
}

Categorize each line item based on what it is. Use the most appropriate category from the list.
Only return the JSON object, no additional text."""

            # Check if Ollama is running before attempting extraction
            try:
                check_response = requests.get("http://localhost:11434/api/tags", timeout=5)
                if check_response.status_code != 200:
                    logger.warning("Ollama service is not responding properly")
                    return self._fallback_extraction("")
            except (ConnectionError, Timeout, RequestException) as e:
                logger.warning(f"Ollama service is not available or not responding: {e}")
                return self._fallback_extraction("")
            
            # Call Ollama API with increased timeout for large models
            payload = {
                "model": self.model,
                "prompt": prompt,
                "images": [file_base64] if not filepath.lower().endswith('.pdf') else [],
                "stream": False,
                "format": "json"
            }
            
            try:
                response = requests.post(
                    self.ollama_url,
                    json=payload,
                    timeout=self.timeout
                )
                
                if response.status_code == 200:
                    result = response.json()
                    extracted_text = result.get('response', '')
                    
                    # Parse JSON from response
                    try:
                        # Clean the response text (remove markdown code blocks if present)
                        cleaned_text = extracted_text.strip()
                        if cleaned_text.startswith('```json'):
                            cleaned_text = cleaned_text[7:]
                        if cleaned_text.startswith('```'):
                            cleaned_text = cleaned_text[3:]
                        if cleaned_text.endswith('```'):
                            cleaned_text = cleaned_text[:-3]
                        cleaned_text = cleaned_text.strip()
                        
                        data = json.loads(cleaned_text)
                        
                        items = data.get('items', [])
                        # Ensure items are properly structured
                        if items and isinstance(items[0], str):
                            # If items is a list of strings, convert to list of dicts
                            items = [{'name': item, 'category': data.get('category', 'Miscellaneous')} if isinstance(item, str) else item for item in items]
                        
                        return {
                            'text': data.get('text', extracted_text),
                            'amount': float(data.get('amount', 0)),
                            'category': data.get('category', 'Miscellaneous'),
                            'merchant': data.get('merchant', 'Unknown Merchant'),
                            'date': data.get('date', datetime.now().date().isoformat()),
                            'items': items,
                            'raw_response': extracted_text
                        }
                    except json.JSONDecodeError:
                        # Fallback: try to extract basic info from text
                        return self._fallback_extraction(extracted_text)
                else:
                    # Fallback extraction if Ollama returns error status
                    logger.warning(f"Ollama returned status code: {response.status_code}")
                    return self._fallback_extraction("")
                    
            except Timeout:
                logger.warning(f"Ollama request timed out after {self.timeout} seconds. Model may be processing large image or Ollama is slow.")
                logger.info("Using fallback extraction with default values. User can edit these values later.")
                return self._fallback_extraction("")
            except ConnectionError:
                logger.error("Could not connect to Ollama service. Ensure Ollama is running on localhost:11434")
                return self._fallback_extraction("")
            except RequestException as e:
                logger.error(f"Request error when connecting to Ollama: {e}")
                return self._fallback_extraction("")
        
        except Exception as e:
            logger.error(f"Unexpected error in AI extraction: {e}", exc_info=True)
            return self._fallback_extraction("")
    
    def _fallback_extraction(self, text=""):
        """
        Fallback extraction when AI fails or times out.
        Returns default values that can be edited later.
        """
        import re
        
        # Try to extract amount
        amount = 0.0
        amount_patterns = [
            r'total[:\s]*[₹\$]?([\d,]+\.?\d*)',
            r'[₹\$]([\d,]+\.?\d*)',
            r'amount[:\s]*[₹\$]?([\d,]+\.?\d*)',
            r'₹([\d,]+\.?\d*)'
        ]
        
        for pattern in amount_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                try:
                    amount = float(match.group(1).replace(',', ''))
                    break
                except:
                    pass
        
        # Try to extract date
        date_str = datetime.now().date().isoformat()
        date_patterns = [
            r'(\d{4}[-/]\d{2}[-/]\d{2})',
            r'(\d{2}[-/]\d{2}[-/]\d{4})'
        ]
        
        for pattern in date_patterns:
            match = re.search(pattern, text)
            if match:
                date_str = match.group(1)
                break
        
        return {
            'text': text or 'No text extracted',
            'amount': amount,
            'category': 'Miscellaneous',
            'merchant': 'Unknown Merchant',
            'date': date_str,
            'items': [],
            'raw_response': text
        }
    
    def generate_insights(self, expenses):
        """Generate AI insights based on expense data"""
        if not expenses:
            return {
                'top_category': 'N/A',
                'total_spent': 0,
                'monthly_average': 0,
                'trend': 'No data available',
                'advice': 'Start uploading bills to get insights!'
            }
        
        # Calculate statistics
        total_spent = sum(exp.get('amount', 0) for exp in expenses)
        category_totals = {}
        monthly_totals = {}
        
        for exp in expenses:
            # Category totals
            cat = exp.get('category', 'Other')
            category_totals[cat] = category_totals.get(cat, 0) + exp.get('amount', 0)
            
            # Monthly totals
            date = exp.get('date', '')
            if date:
                month = date[:7]
                monthly_totals[month] = monthly_totals.get(month, 0) + exp.get('amount', 0)
        
        top_category = max(category_totals.items(), key=lambda x: x[1])[0] if category_totals else 'Other'
        monthly_average = total_spent / len(monthly_totals) if monthly_totals else total_spent
        
        # Determine trend
        if len(monthly_totals) >= 2:
            sorted_months = sorted(monthly_totals.keys())
            recent = monthly_totals[sorted_months[-1]]
            previous = monthly_totals[sorted_months[-2]]
            if recent > previous * 1.1:
                trend = f"Increasing - {((recent/previous - 1) * 100):.1f}% increase"
            elif recent < previous * 0.9:
                trend = f"Decreasing - {((1 - recent/previous) * 100):.1f}% decrease"
            else:
                trend = "Stable spending pattern"
        else:
            trend = "Insufficient data for trend analysis"
        
        # Generate advice
        advice_parts = []
        if total_spent > 0:
            top_spend = category_totals.get(top_category, 0)
            percentage = (top_spend / total_spent) * 100
            advice_parts.append(f"You spend {percentage:.1f}% of your expenses on {top_category}.")
        
        if monthly_average > 0:
            if top_category == 'Food' and category_totals.get('Food', 0) > total_spent * 0.3:
                advice_parts.append("Consider meal planning to reduce food expenses.")
            elif top_category == 'Shopping':
                advice_parts.append("Review your shopping habits - look for discounts and compare prices.")
        
        advice = " ".join(advice_parts) if advice_parts else "Keep tracking your expenses to identify saving opportunities!"
        
        return {
            'top_category': top_category,
            'total_spent': round(total_spent, 2),
            'monthly_average': round(monthly_average, 2),
            'trend': trend,
            'advice': advice,
            'category_breakdown': category_totals
        }

