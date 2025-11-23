"""
ExpensiaAI - Smart Bill Insight & Expense Intelligence System
Main Flask application entry point
"""

from flask import Flask, render_template, request, redirect, url_for, session, jsonify, send_file
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import os
from datetime import datetime
import json

from utils.db_manager import DBManager
from utils.ai_extractor import AIExtractor
from utils.report_generator import ReportGenerator
from utils.logger import setup_logging

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'expensiaai-secret-key-change-in-production-2024')
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size
app.config['ALLOWED_EXTENSIONS'] = {'png', 'jpg', 'jpeg', 'pdf', 'gif', 'webp'}

# Ensure upload directory exists
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs('data', exist_ok=True)
os.makedirs('utils', exist_ok=True)

# Initialize managers
db_manager = DBManager()
ai_extractor = AIExtractor()
report_generator = ReportGenerator()

# Setup logging
logger = setup_logging(app)

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']

def login_required(f):
    """Decorator to require login for routes"""
    from functools import wraps
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

@app.route('/')
def index():
    """Redirect to dashboard if logged in, else to login"""
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    """User login"""
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        
        if not email or not password:
            return render_template('login.html', error='Please fill in all fields')
        
        user = db_manager.get_user_by_email(email)
        if user and check_password_hash(user['password'], password):
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['email'] = user['email']
            return redirect(url_for('dashboard'))
        else:
            return render_template('login.html', error='Invalid email or password')
    
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    """User registration"""
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        
        if not all([username, email, password, confirm_password]):
            return render_template('register.html', error='Please fill in all fields')
        
        if password != confirm_password:
            return render_template('register.html', error='Passwords do not match')
        
        if db_manager.get_user_by_email(email):
            return render_template('register.html', error='Email already registered')
        
        user_id = db_manager.create_user(username, email, password)
        if user_id:
            session['user_id'] = user_id
            session['username'] = username
            session['email'] = email
            return redirect(url_for('dashboard'))
        else:
            return render_template('register.html', error='Registration failed')
    
    return render_template('register.html')

@app.route('/logout')
def logout():
    """User logout"""
    session.clear()
    return redirect(url_for('login'))

@app.route('/dashboard')
@login_required
def dashboard():
    """Main dashboard with expense overview"""
    user_id = session['user_id']
    expenses = db_manager.get_user_expenses(user_id)
    return render_template('dashboard.html', expenses=expenses)

@app.route('/manual-entry', methods=['GET', 'POST'])
@login_required
def manual_entry():
    """Manual bill entry page"""
    if request.method == 'POST':
        data = request.get_json()
        
        user_id = session['user_id']
        amount = float(data.get('amount', 0))
        category = data.get('category', 'Miscellaneous')
        merchant = data.get('merchant', '')
        date = data.get('date', datetime.now().date().isoformat())
        notes = data.get('notes', '')
        
        if amount <= 0:
            return jsonify({'error': 'Amount must be greater than 0'}), 400
        
        # Create manual entry - use placeholder for filename and filepath
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f"manual_{timestamp}"
        filepath = ""  # No file for manual entries
        
        extraction_result = {
            'amount': amount,
            'category': category,
            'merchant': merchant,
            'date': date,
            'text': notes or f'Manual entry: {merchant}',
            'manual_entry': True
        }
        
        result = db_manager.create_bill(
            user_id=user_id,
            filename=filename,
            filepath=filepath,
            extracted_text=extraction_result.get('text', ''),
            amount=amount,
            category=category,
            merchant=merchant,
            date=date,
            raw_data=json.dumps(extraction_result),
            notes=notes
        )
        
        # Check if duplicate was detected
        if isinstance(result, dict) and result.get('duplicate'):
            existing = result.get('existing_bill', {})
            return jsonify({
                'success': False,
                'duplicate': True,
                'message': 'A similar expense already exists',
                'existing_bill': {
                    'id': existing.get('id'),
                    'amount': existing.get('amount'),
                    'merchant': existing.get('merchant'),
                    'date': existing.get('date')
                }
            }), 409
        
        return jsonify({
            'success': True,
            'bill_id': result,
            'data': extraction_result
        })
    
    return render_template('manual_entry.html')

@app.route('/upload', methods=['GET', 'POST'])
@login_required
def upload():
    """Bill upload page"""
    if request.method == 'POST':
        if 'file' not in request.files:
            return jsonify({'error': 'No file provided'}), 400
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'error': 'No file selected'}), 400
        
        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            unique_filename = f"{timestamp}_{filename}"
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], unique_filename)
            file.save(filepath)
            
            # Extract and categorize using AI
            user_id = session['user_id']
            extraction_result = ai_extractor.extract_and_categorize(filepath, user_id)
            
            # Ensure extraction_result always has values (use fallback if None or missing)
            if not extraction_result:
                # Use fallback extraction if AI completely fails
                extraction_result = ai_extractor._fallback_extraction("")
            
            # Ensure all required fields have default values
            if not extraction_result.get('amount'):
                extraction_result['amount'] = 0.0
            if not extraction_result.get('merchant'):
                extraction_result['merchant'] = 'Unknown Merchant'
            if not extraction_result.get('category'):
                extraction_result['category'] = 'Miscellaneous'
            if not extraction_result.get('date'):
                extraction_result['date'] = datetime.now().date().isoformat()
            if not extraction_result.get('text'):
                extraction_result['text'] = 'No text extracted'
            
            # Save to database with duplicate detection
            result = db_manager.create_bill(
                user_id=user_id,
                filename=unique_filename,
                filepath=filepath,
                extracted_text=extraction_result.get('text', 'No text extracted'),
                amount=extraction_result.get('amount', 0),
                category=extraction_result.get('category', 'Miscellaneous'),
                merchant=extraction_result.get('merchant', 'Unknown Merchant'),
                date=extraction_result.get('date', datetime.now().date().isoformat()),
                raw_data=json.dumps(extraction_result)
            )
            
            # Check if duplicate was detected
            if isinstance(result, dict) and result.get('duplicate'):
                existing = result.get('existing_bill', {})
                # Remove the uploaded file since it's a duplicate
                try:
                    os.remove(filepath)
                except:
                    pass
                
                return jsonify({
                    'success': False,
                    'duplicate': True,
                    'message': 'A similar bill already exists',
                    'existing_bill': {
                        'id': existing.get('id'),
                        'filename': existing.get('filename'),
                        'amount': existing.get('amount'),
                        'merchant': existing.get('merchant'),
                        'date': existing.get('date')
                    },
                    'data': extraction_result
                }), 409  # Conflict status code
            
            return jsonify({
                'success': True,
                'bill_id': result,
                'data': extraction_result
            })
    
    return render_template('upload.html')

@app.route('/bills')
@login_required
def bills():
    """View all bills with extracted data and pagination"""
    user_id = session['user_id']
    
    # Build filters from query parameters
    filters = {}
    category_filter = request.args.get('category')
    if category_filter:
        filters['category'] = category_filter
    
    month_filter = request.args.get('month')
    if month_filter:
        filters['month'] = month_filter
    
    year_filter = request.args.get('year')
    if year_filter:
        filters['year'] = year_filter
    
    date_from = request.args.get('date_from')
    if date_from:
        filters['date_from'] = date_from
    
    date_to = request.args.get('date_to')
    if date_to:
        filters['date_to'] = date_to
    
    merchant_search = request.args.get('merchant')
    if merchant_search:
        filters['merchant'] = merchant_search.strip()
    
    amount_min = request.args.get('amount_min')
    if amount_min:
        try:
            filters['amount_min'] = float(amount_min)
        except ValueError:
            pass
    
    amount_max = request.args.get('amount_max')
    if amount_max:
        try:
            filters['amount_max'] = float(amount_max)
        except ValueError:
            pass
    
    # Pagination
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)
    search_query = request.args.get('search', '').strip()
    
    # Get paginated bills
    if search_query:
        result = db_manager.search_bills(user_id, search_query, filters if filters else None, per_page, (page - 1) * per_page)
        bills = result['bills']
        total_count = result['total']
    else:
        result = db_manager.get_user_bills_paginated(user_id, filters if filters else None, page, per_page)
        bills = result['bills']
        total_count = result['total']
    
    total_pages = (total_count + per_page - 1) // per_page
    
    # Get unique categories and years for filter dropdowns
    all_bills = db_manager.get_user_bills(user_id)
    unique_categories = sorted(set(bill.get('category', 'Other') for bill in all_bills))
    unique_years = sorted(set(bill.get('date', '')[:4] for bill in all_bills if bill.get('date')), reverse=True)
    
    return render_template('bills.html', 
                         bills=bills,
                         total_count=total_count,
                         page=page,
                         per_page=per_page,
                         total_pages=total_pages,
                         search_query=search_query,
                         category_filter=category_filter,
                         filters=filters,
                         unique_categories=unique_categories,
                         unique_years=unique_years)

@app.route('/bill/<int:bill_id>')
@login_required
def bill_detail(bill_id):
    """View and edit bill details"""
    user_id = session['user_id']
    bill = db_manager.get_bill_by_id(bill_id, user_id)
    if not bill:
        return redirect(url_for('bills'))
    return render_template('bill_detail.html', bill=bill)

@app.route('/api/bill/<int:bill_id>', methods=['PUT'])
@login_required
def update_bill(bill_id):
    """Update bill details"""
    user_id = session['user_id']
    data = request.get_json()
    
    success = db_manager.update_bill(
        bill_id=bill_id,
        user_id=user_id,
        amount=data.get('amount'),
        category=data.get('category'),
        merchant=data.get('merchant'),
        date=data.get('date'),
        notes=data.get('notes', '')
    )
    
    if success:
        return jsonify({'success': True})
    return jsonify({'error': 'Failed to update bill'}), 400

@app.route('/api/expenses/chart-data')
@login_required
def chart_data():
    """Get expense data for charts"""
    user_id = session['user_id']
    expenses = db_manager.get_user_expenses(user_id)
    bills = db_manager.get_user_bills(user_id)
    
    # Category-wise data
    category_data = {}
    monthly_data = {}
    
    for expense in expenses:
        # Category aggregation
        cat = expense.get('category', 'Other')
        category_data[cat] = category_data.get(cat, 0) + expense.get('amount', 0)
        
        # Monthly aggregation
        date = expense.get('date', '')
        if date:
            month = date[:7]  # YYYY-MM
            monthly_data[month] = monthly_data.get(month, 0) + expense.get('amount', 0)
    
    total_expenses = sum(expense.get('amount', 0) for expense in expenses)
    
    return jsonify({
        'category': {
            'labels': list(category_data.keys()),
            'values': list(category_data.values())
        },
        'monthly': {
            'labels': sorted(monthly_data.keys()),
            'values': [monthly_data[m] for m in sorted(monthly_data.keys())]
        },
        'stats': {
            'total_bills': len(bills),
            'total_expenses': total_expenses
        }
    })

@app.route('/api/insights')
@login_required
def insights():
    """Generate AI insights for user expenses"""
    user_id = session['user_id']
    expenses = db_manager.get_user_expenses(user_id)
    insight = ai_extractor.generate_insights(expenses)
    return jsonify(insight)

@app.route('/export/<format_type>')
@login_required
def export(format_type):
    """Export expenses in various formats with optional filters"""
    user_id = session['user_id']
    
    # Get filters from query parameters for filtered export
    filters = {}
    category_filter = request.args.get('category')
    if category_filter:
        filters['category'] = category_filter
    
    month_filter = request.args.get('month')
    if month_filter:
        filters['month'] = month_filter
    
    year_filter = request.args.get('year')
    if year_filter:
        filters['year'] = year_filter
    
    date_from = request.args.get('date_from')
    if date_from:
        filters['date_from'] = date_from
    
    date_to = request.args.get('date_to')
    if date_to:
        filters['date_to'] = date_to
    
    merchant_search = request.args.get('merchant')
    if merchant_search:
        filters['merchant'] = merchant_search.strip()
    
    amount_min = request.args.get('amount_min')
    if amount_min:
        try:
            filters['amount_min'] = float(amount_min)
        except ValueError:
            pass
    
    amount_max = request.args.get('amount_max')
    if amount_max:
        try:
            filters['amount_max'] = float(amount_max)
        except ValueError:
            pass
    
    # Get filtered bills and convert to expenses format
    bills = db_manager.get_user_bills(user_id, filters if filters else None)
    expenses = []
    for bill in bills:
        expenses.append({
            'id': bill['id'],
            'amount': bill['amount'],
            'category': bill['category'],
            'merchant': bill['merchant'] or 'Unknown',
            'date': bill['date'],
            'notes': bill['notes']
        })
    
    if format_type == 'pdf':
        filepath = report_generator.export_pdf(expenses, session['username'])
        return send_file(filepath, as_attachment=True, download_name='expenses.pdf')
    elif format_type == 'excel':
        filepath = report_generator.export_excel(expenses, session['username'])
        return send_file(filepath, as_attachment=True, download_name='expenses.xlsx')
    elif format_type == 'json':
        filepath = report_generator.export_json(expenses, session['username'])
        return send_file(filepath, as_attachment=True, download_name='expenses.json')
    else:
        return jsonify({'error': 'Invalid format'}), 400

@app.route('/api/bill/<int:bill_id>', methods=['DELETE'])
@login_required
def delete_bill(bill_id):
    """Delete a bill"""
    try:
        user_id = session['user_id']
        success = db_manager.delete_bill(bill_id, user_id)
        if success:
            logger.info(f"User {user_id} deleted bill {bill_id}")
            return jsonify({'success': True})
        return jsonify({'error': 'Failed to delete bill'}), 400
    except Exception as e:
        logger.error(f"Error deleting bill {bill_id}: {str(e)}")
        return jsonify({'error': 'An error occurred'}), 500

# Search endpoint
@app.route('/api/search')
@login_required
def search_bills():
    """Global search across all bill fields"""
    try:
        user_id = session['user_id']
        search_query = request.args.get('q', '').strip()
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 20, type=int)
        
        if not search_query:
            return jsonify({'error': 'Search query is required'}), 400
        
        result = db_manager.search_bills(user_id, search_query, None, per_page, (page - 1) * per_page)
        return jsonify({
            'success': True,
            'bills': result['bills'],
            'total': result['total'],
            'page': page,
            'per_page': per_page
        })
    except Exception as e:
        logger.error(f"Search error: {str(e)}")
        return jsonify({'error': 'Search failed'}), 500

# Search suggestions/autocomplete endpoint
@app.route('/api/search/suggestions')
@login_required
def search_suggestions():
    """Get search suggestions - matching bills that will open View & Edit page"""
    try:
        user_id = session['user_id']
        query = request.args.get('q', '').strip().lower()
        
        if len(query) < 2:
            return jsonify({'success': True, 'suggestions': []})
        
        # Get all bills for the user
        bills = db_manager.get_user_bills(user_id)
        
        # Collect matching bills (not just text suggestions)
        matching_bills = []
        
        for bill in bills:
            bill_id = bill.get('id')
            merchant = (bill.get('merchant') or '').strip()
            category = (bill.get('category') or '').strip()
            notes = (bill.get('notes') or '').strip()
            amount = bill.get('amount', 0) or 0
            date = bill.get('date') or ''
            
            # Check if query matches any field
            matches = False
            display_text = ""
            
            if merchant and query in merchant.lower():
                matches = True
                display_text = merchant
            elif category and query in category.lower():
                matches = True
                display_text = category
            elif notes and query in notes.lower():
                matches = True
                # Show merchant or notes (prefer merchant if available)
                display_text = merchant if merchant else (notes[:40] + '...' if len(notes) > 40 else notes)
            elif amount and (query in str(int(amount)) or query in f"{amount:,.2f}".lower()):
                matches = True
                display_text = merchant if merchant else f"₹{amount:,.2f}"
            
            if matches and bill_id:
                matching_bills.append({
                    'id': bill_id,
                    'text': display_text or merchant or f"Bill #{bill_id}",
                    'merchant': merchant,
                    'category': category,
                    'amount': amount,
                    'date': date
                })
        
        # Sort by relevance (exact merchant matches first, then others) and limit to 10
        matching_bills.sort(key=lambda x: (
            0 if x.get('merchant') and query in x['merchant'].lower() else 1,  # Exact merchant matches first
            x['date'] if x.get('date') else ''  # Then by date (newest first)
        ), reverse=True)
        
        suggestions = matching_bills[:10]
        
        return jsonify({
            'success': True,
            'suggestions': suggestions
        })
    except Exception as e:
        logger.error(f"Search suggestions error: {str(e)}")
        return jsonify({'success': False, 'suggestions': []}), 500

# Image preview
@app.route('/api/bill/<int:bill_id>/image')
@login_required
def get_bill_image(bill_id):
    """Serve bill image file"""
    try:
        user_id = session['user_id']
        bill = db_manager.get_bill_by_id(bill_id, user_id)
        
        if not bill:
            return jsonify({'error': 'Bill not found'}), 404
        
        filepath = bill.get('filepath')
        if not filepath:
            return jsonify({'error': 'No image associated with this bill'}), 404
        
        if not os.path.exists(filepath):
            return jsonify({'error': 'Image file not found on server'}), 404
        
        return send_file(filepath)
    except Exception as e:
        logger.error(f"Get bill image error: {str(e)}")
        return jsonify({'error': 'Failed to load image'}), 500

# User profile/settings
@app.route('/profile', methods=['GET'])
@login_required
def profile():
    """User profile and settings page"""
    user_id = session['user_id']
    user = db_manager.get_user_by_id(user_id)
    return render_template('profile.html', user=user)

@app.route('/api/profile', methods=['PUT'])
@login_required
def update_profile():
    """Update user profile"""
    try:
        user_id = session['user_id']
        data = request.get_json()
        
        success = db_manager.update_user(
            user_id,
            data.get('username'),
            data.get('email')
        )
        
        if success:
            if data.get('username'):
                session['username'] = data['username']
            if data.get('email'):
                session['email'] = data['email']
            logger.info(f"User {user_id} updated profile")
            return jsonify({'success': True})
        return jsonify({'error': 'Failed to update profile'}), 400
    except Exception as e:
        logger.error(f"Update profile error: {str(e)}")
        return jsonify({'error': 'Failed to update profile'}), 500

@app.route('/api/profile/password', methods=['PUT'])
@login_required
def update_password():
    """Update user password"""
    try:
        user_id = session['user_id']
        data = request.get_json()
        current_password = data.get('current_password')
        new_password = data.get('new_password')
        
        if not current_password or not new_password:
            return jsonify({'error': 'Both passwords are required'}), 400
        
        # Verify current password
        user = db_manager.get_user_by_id(user_id)
        if not user or not check_password_hash(user['password'], current_password):
            return jsonify({'error': 'Current password is incorrect'}), 401
        
        # Update password
        success = db_manager.update_user_password(user_id, new_password)
        
        if success:
            logger.info(f"User {user_id} updated password")
            return jsonify({'success': True})
        return jsonify({'error': 'Failed to update password'}), 400
    except Exception as e:
        logger.error(f"Update password error: {str(e)}")
        return jsonify({'error': 'Failed to update password'}), 500

# Error handlers
@app.errorhandler(404)
def not_found(error):
    logger.warning(f"404 error: {request.url}")
    return render_template('error.html', error_code=404, message='Page not found'), 404

@app.errorhandler(500)
def internal_error(error):
    logger.error(f"500 error: {str(error)}")
    return render_template('error.html', error_code=500, message='Internal server error'), 500

@app.errorhandler(413)
def too_large(error):
    logger.warning(f"413 error: File too large")
    return jsonify({'error': 'File too large'}), 413

if __name__ == '__main__':
    db_manager.init_db()
    app.run(debug=True, host='0.0.0.0', port=5000)

