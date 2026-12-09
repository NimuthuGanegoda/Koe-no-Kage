@echo off
setlocal enabledelayedexpansion

echo === Koe-no-Kage (Shadow of Voice) : Windows Setup ===

python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo Error: Python is not installed or not in PATH.
    echo Install Python 3.10+ from python.org and enable "Add Python to PATH".
    pause
    exit /b 1
)

echo Installing uv package manager...
pip install uv

echo Installing core dependencies...
uv pip install -r requirements\requirements.txt
uv pip install -r requirements\extra-req.txt --no-deps
uv pip install google-auth google-auth-oauthlib

echo --------------------------------------------------------
echo Optional: Google Application Default Credentials (ADC)
echo --------------------------------------------------------
gcloud auth application-default login || (
    echo Note: gcloud CLI not found.
    echo Install Google Cloud SDK for browser login, or set API keys in .env / configs\character_config.yaml.
)

echo Downloading NLTK language assets...
python -c "import nltk; nltk.download('averaged_perceptron_tagger'); nltk.download('cmudict')"

echo.
echo Koe-no-Kage setup complete.
echo Run 'run_web.bat' to launch the Web API, or 'python main.py --chat' for terminal mode.
pause
