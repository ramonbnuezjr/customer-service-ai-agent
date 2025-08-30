#!/usr/bin/env python3
"""
Startup script for the Customer Service AI Agent
"""

import os
import sys
import subprocess
import time
from pathlib import Path

def check_dependencies():
    """Check if required dependencies are installed"""
    print("Checking dependencies...")
    
    try:
        import fastapi
        import uvicorn
        import boto3
        print("✓ Python dependencies are installed")
    except ImportError as e:
        print(f"✗ Missing Python dependency: {e}")
        print("Please run: pip install -r requirements.txt")
        return False
    
    return True

def check_environment():
    """Check environment configuration"""
    print("Checking environment configuration...")
    
    # Check if .env file exists
    env_file = Path(".env")
    if not env_file.exists():
        print("⚠ No .env file found")
        print("Please copy env.example to .env and configure your settings")
        return False
    
    # Check AWS configuration
    aws_region = os.getenv('AWS_DEFAULT_REGION')
    if not aws_region:
        print("⚠ AWS_DEFAULT_REGION not set")
        print("Please set AWS_DEFAULT_REGION in your .env file")
        return False
    
    print(f"✓ Environment configured (AWS Region: {aws_region})")
    return True

def start_backend():
    """Start the FastAPI backend"""
    print("Starting backend server...")
    
    try:
        # Change to src/lambda directory
        os.chdir("src/lambda")
        
        # Start the server
        cmd = [
            sys.executable, "-m", "uvicorn", 
            "main:app", 
            "--host", "0.0.0.0", 
            "--port", "8000", 
            "--reload"
        ]
        
        print(f"Running: {' '.join(cmd)}")
        subprocess.run(cmd)
        
    except KeyboardInterrupt:
        print("\nBackend server stopped")
    except Exception as e:
        print(f"Error starting backend: {e}")
        return False
    
    return True

def start_frontend():
    """Start the React frontend"""
    print("Starting frontend development server...")
    
    try:
        # Check if node_modules exists
        if not Path("node_modules").exists():
            print("Installing Node.js dependencies...")
            subprocess.run(["npm", "install"], check=True)
        
        # Start the development server
        print("Starting frontend...")
        subprocess.run(["npm", "run", "dev"], check=True)
        
    except KeyboardInterrupt:
        print("\nFrontend server stopped")
    except Exception as e:
        print(f"Error starting frontend: {e}")
        return False
    
    return True

def main():
    """Main startup function"""
    print("🚀 Customer Service AI Agent - Startup")
    print("=" * 50)
    
    # Check dependencies
    if not check_dependencies():
        sys.exit(1)
    
    # Check environment
    if not check_environment():
        print("\nPlease configure your environment and try again.")
        sys.exit(1)
    
    print("\nStarting services...")
    print("Press Ctrl+C to stop all services")
    
    try:
        # Start backend in a separate process
        backend_process = subprocess.Popen([
            sys.executable, "start.py", "--backend"
        ])
        
        # Wait a bit for backend to start
        time.sleep(3)
        
        # Start frontend
        frontend_process = subprocess.Popen([
            sys.executable, "start.py", "--frontend"
        ])
        
        # Wait for both processes
        backend_process.wait()
        frontend_process.wait()
        
    except KeyboardInterrupt:
        print("\n🛑 Stopping services...")
        
        # Terminate processes
        if 'backend_process' in locals():
            backend_process.terminate()
        if 'frontend_process' in locals():
            frontend_process.terminate()
        
        print("Services stopped")
    
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    if len(sys.argv) > 1:
        if sys.argv[1] == "--backend":
            start_backend()
        elif sys.argv[1] == "--frontend":
            start_frontend()
        else:
            print(f"Unknown option: {sys.argv[1]}")
            sys.exit(1)
    else:
        main()
