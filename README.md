# ExpensiaAI – Smart Bill Insight & Expense Intelligence System

A production-ready Flask web application for intelligent bill processing, expense tracking, and financial insights powered by AI.

## Features

- **User Authentication**: Secure registration and login system with persistent storage
- **Bill Upload**: Support for image files (PNG, JPG, JPEG, GIF, WEBP) and PDF documents
- **AI-Powered Extraction**: Automatic text extraction and categorization using Ollama (qwen3-vl:235b-cloud model)
- **Expense Management**: View, edit, and manage all your bills with structured data
- **Dashboard Analytics**: Interactive charts showing category-wise and monthly expense trends
- **AI Insights**: Intelligent analysis of spending patterns, trends, and personalized advice
- **Export Functionality**: Export expense reports in PDF, Excel, and JSON formats
- **Modern UI**: Beautiful, responsive interface with dark/light mode, Lottie animations, and 3D icons
- **Data Persistence**: SQLite database with JSON backup/sync layer

## Prerequisites

- Python 3.8 or higher
- Ollama installed and running with the `qwen3-vl:235b-cloud` model

### Installing Ollama

1. Download and install Ollama from [https://ollama.ai](https://ollama.ai)
2. Pull the required model:
   ```bash
   ollama pull qwen3-vl:235b-cloud
   ```
3. Start Ollama server (should run on `http://localhost:11434` by default)

## Installation

1. Clone or navigate to the project directory

2. Install Python dependencies:
   ```bash
   pip install -r requirements.txt
   ```

3. Create necessary directories (they will be created automatically, but you can create them manually):
   ```bash
   mkdir uploads data exports
   ```

## Configuration

The application uses environment variables for configuration (optional):

- `SECRET_KEY`: Flask session secret key (defaults to a development key)

For production, set a secure secret key:
```bash
export SECRET_KEY="your-secure-secret-key-here"
```

## Running the Application

1. Ensure Ollama is running:
   ```bash
   ollama serve
   ```

2. Start the Flask application:
   ```bash
   python app.py
   ```

3. Open your browser and navigate to:
   ```
   http://localhost:5000
   ```

## Usage

1. **Register/Login**: Create an account or login with existing credentials
2. **Upload Bills**: Upload bill images or PDFs through the upload page
3. **Review Extraction**: AI automatically extracts amount, merchant, date, and category
4. **Edit Data**: Correct any extracted information through the bill detail page
5. **View Dashboard**: See analytics, charts, and AI insights on the dashboard
6. **Export Reports**: Download expense summaries in your preferred format

## Project Structure

```
LP - Bill/
├── app.py                  # Main Flask application
├── requirements.txt        # Python dependencies
├── README.md              # This file
├── utils/                 # Utility modules
│   ├── __init__.py
│   ├── db_manager.py      # Database operations and JSON sync
│   ├── ai_extractor.py    # Ollama AI integration
│   └── report_generator.py # PDF/Excel/JSON export
├── templates/             # HTML templates
│   ├── base.html          # Base template with navigation
│   ├── login.html         # Login page
│   ├── register.html      # Registration page
│   ├── dashboard.html     # Main dashboard
│   ├── upload.html        # Bill upload interface
│   ├── bills.html         # Bills listing
│   └── bill_detail.html   # Bill edit page
├── data/                  # Database and backups (auto-created)
│   ├── expensiaai.db      # SQLite database
│   └── backup.json        # JSON backup
├── uploads/               # Uploaded bill files (auto-created)
└── exports/               # Exported reports (auto-created)
```

## Database

The application uses SQLite for primary storage with automatic JSON backup. Data persists across restarts:

- **Users**: Stored in `users` table
- **Bills**: Stored in `bills` table with extracted data
- **Backup**: Automatic JSON sync in `data/backup.json`

## AI Integration

The system uses Ollama with the `qwen3-vl:235b-cloud` model for:
- Text extraction from bill images/PDFs
- Automatic categorization
- Expense data structuring

If Ollama is unavailable, the system falls back to basic regex-based extraction.

## Features in Detail

### Dashboard
- Real-time expense statistics
- Interactive pie chart for category distribution
- Line chart for monthly trends
- AI-generated spending insights and advice

### Bill Management
- View all uploaded bills
- Edit extracted information
- Delete bills
- View original extracted text

### Export Options
- **PDF**: Formatted expense report with summary
- **Excel**: Spreadsheet with all expense details
- **JSON**: Machine-readable data export

## Troubleshooting

### Ollama Connection Issues
If AI extraction fails:
1. Ensure Ollama is running: `ollama serve`
2. Verify model is installed: `ollama list`
3. Check Ollama API is accessible at `http://localhost:11434`

### File Upload Issues
- Maximum file size: 16MB
- Supported formats: PNG, JPG, JPEG, PDF, GIF, WEBP
- Ensure `uploads/` directory has write permissions

## Security Notes

- Change the `SECRET_KEY` in production
- Use environment variables for sensitive configuration
- Consider using a production WSGI server (gunicorn, uWSGI) for deployment
- Implement rate limiting for production use
- Add HTTPS/SSL for production deployment

## License

This project is provided as-is for demonstration purposes.

## Support

For issues or questions, please review the code comments and ensure all prerequisites are met.

