"""
Database Manager - Handles SQLite operations and JSON sync
"""

import sqlite3
import json
import os
from datetime import datetime
from werkzeug.security import generate_password_hash

class DBManager:
    def __init__(self):
        self.db_path = 'data/expensiaai.db'
        self.json_backup_path = 'data/backup.json'
        os.makedirs('data', exist_ok=True)
        self.init_db()
    
    def get_connection(self):
        """Get database connection"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def init_db(self):
        """Initialize database tables"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        # Users table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                email TEXT NOT NULL UNIQUE,
                password TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Bills table - filepath is nullable for manual entries
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS bills (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                filename TEXT NOT NULL,
                filepath TEXT,  -- Nullable for manual entries
                extracted_text TEXT,
                amount REAL DEFAULT 0,
                category TEXT DEFAULT 'Other',
                merchant TEXT,
                date DATE,
                notes TEXT,
                raw_data TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        ''')
        
        # Migration: Update existing NOT NULL constraint if table exists with old schema
        # SQLite doesn't support ALTER COLUMN, so we'll rely on the new CREATE TABLE
        # to handle new tables. For existing tables, empty strings will work.
        
        # Create indexes for performance
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_bills_user_id ON bills(user_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_bills_date ON bills(date)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_bills_category ON bills(category)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_bills_merchant ON bills(merchant)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_users_email ON users(email)')
        
        conn.commit()
        conn.close()
        self.sync_to_json()
    
    def create_user(self, username, email, password):
        """Create a new user"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        try:
            hashed_password = generate_password_hash(password)
            cursor.execute('''
                INSERT INTO users (username, email, password)
                VALUES (?, ?, ?)
            ''', (username, email, hashed_password))
            user_id = cursor.lastrowid
            conn.commit()
            self.sync_to_json()
            return user_id
        except sqlite3.IntegrityError:
            return None
        finally:
            conn.close()
    
    def get_user_by_email(self, email):
        """Get user by email"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM users WHERE email = ?', (email,))
        row = cursor.fetchone()
        conn.close()
        
        if row:
            return dict(row)
        return None
    
    def get_user_by_id(self, user_id):
        """Get user by ID"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM users WHERE id = ?', (user_id,))
        row = cursor.fetchone()
        conn.close()
        
        if row:
            return dict(row)
        return None
    
    def check_duplicate_bill(self, user_id, amount, merchant='', date=None, tolerance=0.01):
        """Check if a similar bill already exists (duplicate detection)"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        # Check for bills with same amount (within tolerance), merchant, and date
        if date:
            cursor.execute('''
                SELECT id, filename, amount, merchant, date FROM bills
                WHERE user_id = ? 
                AND ABS(amount - ?) <= ?
                AND (merchant = ? OR merchant LIKE ? OR ? LIKE '%' || merchant || '%')
                AND date = ?
            ''', (user_id, amount, tolerance, merchant, f'%{merchant}%', merchant, date))
        else:
            # If no date, check for same amount and merchant within last 7 days
            cursor.execute('''
                SELECT id, filename, amount, merchant, date FROM bills
                WHERE user_id = ? 
                AND ABS(amount - ?) <= ?
                AND (merchant = ? OR merchant LIKE ? OR ? LIKE '%' || merchant || '%')
                AND created_at >= datetime('now', '-7 days')
            ''', (user_id, amount, tolerance, merchant, f'%{merchant}%', merchant))
        
        duplicate = cursor.fetchone()
        conn.close()
        
        if duplicate:
            return dict(duplicate)
        return None
    
    def create_bill(self, user_id, filename, filepath, extracted_text='', amount=0, 
                    category='Miscellaneous', merchant='', date=None, raw_data='', notes=''):
        """Create a new bill record with duplicate detection"""
        # Check for duplicates first
        duplicate = self.check_duplicate_bill(user_id, amount, merchant, date)
        
        if duplicate:
            # Return duplicate info instead of creating new bill
            return {'duplicate': True, 'existing_bill': duplicate}
        
        conn = self.get_connection()
        cursor = conn.cursor()
        
        if date is None:
            date = datetime.now().date().isoformat()
        
        cursor.execute('''
            INSERT INTO bills (user_id, filename, filepath, extracted_text, amount, 
                             category, merchant, date, notes, raw_data)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (user_id, filename, filepath, extracted_text, amount, category, 
              merchant, date, notes, raw_data))
        
        bill_id = cursor.lastrowid
        conn.commit()
        conn.close()
        self.sync_to_json()
        return bill_id
    
    def get_user_bills(self, user_id, filters=None):
        """Get all bills for a user with optional filters"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        query = 'SELECT * FROM bills WHERE user_id = ?'
        params = [user_id]
        
        if filters:
            conditions = []
            
            # Category filter
            if filters.get('category'):
                conditions.append('category = ?')
                params.append(filters['category'])
            
            # Month filter (YYYY-MM format)
            if filters.get('month'):
                conditions.append("strftime('%Y-%m', date) = ?")
                params.append(filters['month'])
            
            # Year filter
            if filters.get('year'):
                conditions.append("strftime('%Y', date) = ?")
                params.append(filters['year'])
            
            # Date range filter
            if filters.get('date_from'):
                conditions.append('date >= ?')
                params.append(filters['date_from'])
            
            if filters.get('date_to'):
                conditions.append('date <= ?')
                params.append(filters['date_to'])
            
            # Merchant search (case-insensitive)
            if filters.get('merchant'):
                conditions.append('merchant LIKE ?')
                params.append(f'%{filters["merchant"]}%')
            
            # Amount range filter
            if filters.get('amount_min') is not None:
                conditions.append('amount >= ?')
                params.append(float(filters['amount_min']))
            
            if filters.get('amount_max') is not None:
                conditions.append('amount <= ?')
                params.append(float(filters['amount_max']))
            
            if conditions:
                query += ' AND ' + ' AND '.join(conditions)
        
        query += ' ORDER BY created_at DESC'
        
        cursor.execute(query, params)
        rows = cursor.fetchall()
        conn.close()
        
        return [dict(row) for row in rows]
    
    def get_user_expenses(self, user_id):
        """Get all expenses (bills) for a user as expense records"""
        bills = self.get_user_bills(user_id)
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
        return expenses
    
    def get_bill_by_id(self, bill_id, user_id):
        """Get a specific bill by ID"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('''
            SELECT * FROM bills 
            WHERE id = ? AND user_id = ?
        ''', (bill_id, user_id))
        
        row = cursor.fetchone()
        conn.close()
        
        if row:
            return dict(row)
        return None
    
    def update_bill(self, bill_id, user_id, amount=None, category=None, 
                   merchant=None, date=None, notes=None):
        """Update bill details"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        updates = []
        values = []
        
        if amount is not None:
            updates.append('amount = ?')
            values.append(amount)
        if category is not None:
            updates.append('category = ?')
            values.append(category)
        if merchant is not None:
            updates.append('merchant = ?')
            values.append(merchant)
        if date is not None:
            updates.append('date = ?')
            values.append(date)
        if notes is not None:
            updates.append('notes = ?')
            values.append(notes)
        
        if not updates:
            return False
        
        values.extend([bill_id, user_id])
        query = f"UPDATE bills SET {', '.join(updates)} WHERE id = ? AND user_id = ?"
        
        cursor.execute(query, values)
        conn.commit()
        success = cursor.rowcount > 0
        conn.close()
        
        if success:
            self.sync_to_json()
        return success
    
    def delete_bill(self, bill_id, user_id):
        """Delete a bill and its associated file"""
        import os
        
        conn = self.get_connection()
        cursor = conn.cursor()
        
        # Get filepath before deleting
        cursor.execute('SELECT filepath FROM bills WHERE id = ? AND user_id = ?', (bill_id, user_id))
        row = cursor.fetchone()
        filepath = row[0] if row else None
        
        # Delete the database record
        cursor.execute('DELETE FROM bills WHERE id = ? AND user_id = ?', (bill_id, user_id))
        conn.commit()
        success = cursor.rowcount > 0
        conn.close()
        
        # Delete the associated file if it exists
        if success and filepath and os.path.exists(filepath):
            try:
                os.remove(filepath)
            except Exception as e:
                print(f"Warning: Could not delete file {filepath}: {e}")
        
        if success:
            self.sync_to_json()
        return success
    
    def sync_to_json(self):
        """Sync database to JSON backup"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            # Get all users
            cursor.execute('SELECT * FROM users')
            users = [dict(row) for row in cursor.fetchall()]
            
            # Get all bills
            cursor.execute('SELECT * FROM bills')
            bills = [dict(row) for row in cursor.fetchall()]
            
            conn.close()
            
            # Write to JSON
            backup_data = {
                'users': users,
                'bills': bills,
                'last_sync': datetime.now().isoformat()
            }
            
            with open(self.json_backup_path, 'w', encoding='utf-8') as f:
                json.dump(backup_data, f, indent=2, default=str)
        
        except Exception as e:
            print(f"Error syncing to JSON: {e}")
    
    def restore_from_json(self):
        """Restore database from JSON backup"""
        if not os.path.exists(self.json_backup_path):
            return False
        
        try:
            with open(self.json_backup_path, 'r', encoding='utf-8') as f:
                backup_data = json.load(f)
            
            conn = self.get_connection()
            cursor = conn.cursor()
            
            # Clear existing data
            cursor.execute('DELETE FROM bills')
            cursor.execute('DELETE FROM users')
            
            # Restore users
            for user in backup_data.get('users', []):
                cursor.execute('''
                    INSERT INTO users (id, username, email, password, created_at)
                    VALUES (?, ?, ?, ?, ?)
                ''', (user['id'], user['username'], user['email'], 
                      user['password'], user.get('created_at')))
            
            # Restore bills
            for bill in backup_data.get('bills', []):
                cursor.execute('''
                    INSERT INTO bills (id, user_id, filename, filepath, extracted_text,
                                     amount, category, merchant, date, notes, raw_data, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (bill['id'], bill['user_id'], bill['filename'], bill['filepath'],
                      bill.get('extracted_text'), bill.get('amount', 0),
                      bill.get('category', 'Other'), bill.get('merchant'),
                      bill.get('date'), bill.get('notes'), bill.get('raw_data'),
                      bill.get('created_at')))
            
            conn.commit()
            conn.close()
            return True
        
        except Exception as e:
            print(f"Error restoring from JSON: {e}")
            return False
    
    # Search and Pagination Methods
    def search_bills(self, user_id, search_query, filters=None, limit=None, offset=None):
        """Search bills across all fields with optional filters and pagination"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        query = 'SELECT * FROM bills WHERE user_id = ?'
        params = [user_id]
        
        conditions = []
        
        # Global search across multiple fields
        if search_query and search_query.strip():
            search_term = f'%{search_query.strip()}%'
            conditions.append('''
                (merchant LIKE ? OR category LIKE ? OR notes LIKE ? 
                 OR extracted_text LIKE ? OR CAST(amount AS TEXT) LIKE ?)
            ''')
            params.extend([search_term, search_term, search_term, search_term, search_term])
        
        # Apply additional filters
        if filters:
            if filters.get('category'):
                conditions.append('category = ?')
                params.append(filters['category'])
            
            if filters.get('month'):
                conditions.append("strftime('%Y-%m', date) = ?")
                params.append(filters['month'])
            
            if filters.get('year'):
                conditions.append("strftime('%Y', date) = ?")
                params.append(filters['year'])
            
            if filters.get('date_from'):
                conditions.append('date >= ?')
                params.append(filters['date_from'])
            
            if filters.get('date_to'):
                conditions.append('date <= ?')
                params.append(filters['date_to'])
            
            if filters.get('merchant'):
                conditions.append('merchant LIKE ?')
                params.append(f'%{filters["merchant"]}%')
            
            if filters.get('amount_min') is not None:
                conditions.append('amount >= ?')
                params.append(float(filters['amount_min']))
            
            if filters.get('amount_max') is not None:
                conditions.append('amount <= ?')
                params.append(float(filters['amount_max']))
        
        if conditions:
            query += ' AND ' + ' AND '.join(conditions)
        
        query += ' ORDER BY created_at DESC'
        
        # Add pagination
        if limit:
            query += f' LIMIT {limit}'
        if offset:
            query += f' OFFSET {offset}'
        
        cursor.execute(query, params)
        rows = cursor.fetchall()
        
        # Get total count for pagination - rebuild params list
        count_query = 'SELECT COUNT(*) FROM bills WHERE user_id = ?'
        count_params = [user_id]
        
        # Rebuild conditions and params for count query
        count_conditions = []
        
        # Global search across multiple fields
        if search_query and search_query.strip():
            search_term = f'%{search_query.strip()}%'
            count_conditions.append('''
                (merchant LIKE ? OR category LIKE ? OR notes LIKE ? 
                 OR extracted_text LIKE ? OR CAST(amount AS TEXT) LIKE ?)
            ''')
            count_params.extend([search_term, search_term, search_term, search_term, search_term])
        
        # Apply additional filters
        if filters:
            if filters.get('category'):
                count_conditions.append('category = ?')
                count_params.append(filters['category'])
            
            if filters.get('month'):
                count_conditions.append("strftime('%Y-%m', date) = ?")
                count_params.append(filters['month'])
            
            if filters.get('year'):
                count_conditions.append("strftime('%Y', date) = ?")
                count_params.append(filters['year'])
            
            if filters.get('date_from'):
                count_conditions.append('date >= ?')
                count_params.append(filters['date_from'])
            
            if filters.get('date_to'):
                count_conditions.append('date <= ?')
                count_params.append(filters['date_to'])
            
            if filters.get('merchant'):
                count_conditions.append('merchant LIKE ?')
                count_params.append(f'%{filters["merchant"]}%')
            
            if filters.get('amount_min') is not None:
                count_conditions.append('amount >= ?')
                count_params.append(float(filters['amount_min']))
            
            if filters.get('amount_max') is not None:
                count_conditions.append('amount <= ?')
                count_params.append(float(filters['amount_max']))
        
        if count_conditions:
            count_query += ' AND ' + ' AND '.join(count_conditions)
        
        cursor.execute(count_query, count_params)
        total_count = cursor.fetchone()[0]
        
        conn.close()
        
        return {
            'bills': [dict(row) for row in rows],
            'total': total_count
        }
    
    def get_user_bills_paginated(self, user_id, filters=None, page=1, per_page=20):
        """Get bills with pagination"""
        offset = (page - 1) * per_page
        result = self.search_bills(user_id, None, filters, per_page, offset)
        return result
    
    # Update user profile
    def update_user(self, user_id, username=None, email=None):
        """Update user profile"""
        conn = self.get_connection()
        cursor = conn.cursor()
        updates = []
        values = []
        
        if username is not None:
            updates.append('username = ?')
            values.append(username)
        if email is not None:
            updates.append('email = ?')
            values.append(email)
        
        if not updates:
            conn.close()
            return False
        
        values.append(user_id)
        query = f"UPDATE users SET {', '.join(updates)} WHERE id = ?"
        cursor.execute(query, values)
        conn.commit()
        success = cursor.rowcount > 0
        conn.close()
        if success:
            self.sync_to_json()
        return success
    
    def update_user_password(self, user_id, new_password):
        """Update user password"""
        from werkzeug.security import generate_password_hash
        conn = self.get_connection()
        cursor = conn.cursor()
        hashed_password = generate_password_hash(new_password)
        cursor.execute('UPDATE users SET password = ? WHERE id = ?', (hashed_password, user_id))
        conn.commit()
        success = cursor.rowcount > 0
        conn.close()
        if success:
            self.sync_to_json()
        return success

