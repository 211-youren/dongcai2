"""
API Key Diagnostic Tool
========================

This script will:
1. Read your .env file directly
2. Test the API key against DeepSeek
3. Show exactly what's happening
"""

import sys
import os
import json
from pathlib import Path
import io

# Fix encoding
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

PROJECT_ROOT = Path(__file__).parent
ENV_FILE = PROJECT_ROOT / '.env'


def read_env_file():
    """Read and parse .env file"""
    if not ENV_FILE.exists():
        print(f" .env file not found at: {ENV_FILE}")
        return {}
    
    env_vars = {}
    content = ENV_FILE.read_text(encoding='utf-8')
    
    for line_num, line in enumerate(content.split('\n'), 1):
        line = line.strip()
        
        # Skip comments and empty lines
        if not line or line.startswith('#'):
            continue
        
        # Parse KEY=VALUE
        if '=' in line:
            key, value = line.split('=', 1)
            key = key.strip()
            value = value.split('#')[0].strip() if '#' in value else value.strip()
            
            # Remove quotes
            if (value.startswith('"') and value.endswith('"')) or \
               (value.startswith("'") and value.endswith("'")):
                value = value[1:-1]
            
            env_vars[key] = value
            
            if 'API_KEY' in key.upper() or 'KEY' in key.upper():
                print(f"   Line {line_num}: {key}={value[:8]}...{value[-4:] if len(value) > 12 else ''}")
    
    return env_vars


def test_deepseek_api(api_key: str, base_url: str):
    """Test if API key works with DeepSeek"""
    
    print(f"\n{'='*70}")
    print("  Testing DeepSeek API Connection")
    print('='*70)
    
    try:
        import openai
        
        client = openai.OpenAI(
            api_key=api_key,
            base_url=base_url,
            timeout=10,
        )
        
        print(f"\n   Sending test request to DeepSeek...")
        print(f"     URL: {base_url}")
        print(f"     Key: {api_key[:8]}...{api_key[-4:]}")
        
        # Simple test - just list models (should work with valid key)
        response = client.models.list()
        
        print(f"\n   SUCCESS! API Key is VALID!")
        print(f"     Response received from server")
        print(f"     Your account is active")
        
        return True
        
    except openai.AuthenticationError as e:
        print(f"\n   AUTHENTICATION FAILED!")
        error_msg = str(e)
        print(f"     Error: {error_msg}")
        
        if 'invalid' in error_msg.lower():
            print(f"\n   Diagnosis:")
            print(f"     The API key you provided is INVALID.")
            print(f"     Possible reasons:")
            print(f"     1. Copied incorrectly (extra spaces/newlines)")
            print(f"     2. Key was revoked or expired")
            print(f"     3. Not a real DeepSeek API key")
            
        elif 'insufficient' in error_msg.lower() or 'quota' in error_msg.lower():
            print(f"\n   Diagnosis:")
            print(f"     Your API key is valid but has NO CREDITS/QUOTA")
            print(f"     Solution: Add credits at https://platform.deepseek.com/")
            
        return False
        
    except openai.RateLimitError as e:
        print(f"\n    RATE LIMITED!")
        print(f"     Error: {e}")
        print(f"     Your key is valid but rate limited. Try again later.")
        return True  # Key is valid
        
    except openai.ConnectionError as e:
        print(f"\n   CONNECTION ERROR!")
        print(f"     Cannot reach DeepSeek server: {e}")
        print(f"     Check your internet connection")
        return False
        
    except Exception as e:
        print(f"\n   UNEXPECTED ERROR!")
        print(f"     Type: {type(e).__name__}")
        print(f"     Error: {e}")
        return False


def main():
    print("\n" + "="*70)
    print("   API Key Diagnostic Tool v1.0")
    print("="*70)
    
    print(f"\n[Step 1] Reading .env file...")
    print(f"   Location: {ENV_FILE}")
    status = "Yes" if ENV_FILE.exists() else "No"
    print(f"   Exists: {status}")
    
    env_vars = read_env_file()
    
    api_key = env_vars.get('LLM_API_KEY')
    base_url = env_vars.get('LLM_BASE_URL', 'https://api.deepseek.com/v1')
    
    print(f"\n[Step 2] Checking configuration...")
    
    if not api_key or api_key in ['your-api-key', 'sk-你的真实DeepSeek-API-Key-在这里粘贴', '']:
        print(f"\n   No valid LLM_API_KEY found in .env!")
        print(f"\n  Current value: '{api_key}'")
        print(f"\n  Please run: python quick_setup_api_key.py")
        return
    
    print(f"    LLM_API_KEY found")
    print(f"      Length: {len(api_key)} characters")
    format_status = "Valid (starts with sk-)" if api_key.startswith('sk-') else "Invalid"
    print(f"      Format: {format_status}")
    print(f"    LLM_BASE_URL: {base_url}")
    
    # Test the API
    is_valid = test_deepseek_api(api_key, base_url)
    
    print(f"\n" + "="*70)
    print("   Summary")
    print("="*70)
    
    if is_valid:
        print(f"\n   GREAT! Your API Key is working!")
        print(f"\n  Next step:")
        print(f"     python test_sentiment_pipeline.py")
        print(f"\n  This will run the FULL pipeline:")
        print(f"     1. Collect posts from Guba ( already working)")
        print(f"     2. Analyze with DeepSeek AI (now ready!)")
    else:
        print(f"\n   Your API Key needs attention")
        print(f"\n  Recommended actions:")
        print(f"  1. Go to: https://platform.deepseek.com/")
        print(f"  2. Login and check your API Keys")
        print(f"  3. Create a NEW key (old one may be invalid)")
        print(f"  4. Copy it CAREFULLY (no extra spaces)")
        print(f"  5. Run: python quick_setup_api_key.py")
        print(f"  6. Then run this diagnostic again")
    
    print("\n" + "="*70 + "\n")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n[BYE] User cancelled")
    except ImportError as e:
        print(f"\n Missing package: {e}")
        print(f"Run: pip install openai")
    except Exception as e:
        print(f"\n Error: {e}")
        import traceback
        traceback.print_exc()
