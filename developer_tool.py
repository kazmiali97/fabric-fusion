#!/usr/bin/env python3
"""
Developer Administration Tool for Fabric Fusion Project

Provides utility functions for developers to manage and maintain the application:
- Database resets (users, dashboard, image logs)
- Configuration display and validation
- File system cleanup
- Application health checks
- Log management
- Development environment setup

SAFETY WARNING: This tool contains destructive operations that can permanently
delete data. It is designed for development use only.

Usage:
    python developer_tool.py --help
    python developer_tool.py reset-all
    python developer_tool.py show-config
    python developer_tool.py health-check
    
    # In non-development environments, requires safety override:
    python developer_tool.py reset-all --allow-risky 2025-08-03
"""

import argparse
import os
import json
import sqlite3
import shutil
from pathlib import Path
from typing import Dict, Any, List, Optional
from datetime import datetime
import sys

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent / 'src'))

from src.config import get_config, Config, DevelopmentConfig, ProductionConfig, TestingConfig
from src.core.database import SwatchLogger
from src.web.user_manager import UserManager
from src.web.dashboard_storage import DashboardJobStorage


class DeveloperTool:
    """Main developer administration tool."""
    
    # Commands that are considered destructive and require safety checks
    DESTRUCTIVE_COMMANDS = {
        'reset-all', 'reset-users', 'reset-dashboard', 'reset-logs', 'cleanup'
    }
    
    def __init__(self, allow_risky_date: Optional[str] = None):
        """Initialize the developer tool."""
        self.config = get_config()
        self.config.ensure_directories()
        self.allow_risky_date = allow_risky_date
        
    def _is_development_environment(self) -> bool:
        """Check if we're running in a development environment."""
        env = os.environ.get('FLASK_ENV', 'development').lower()
        return env == 'development' or isinstance(self.config, DevelopmentConfig)
    
    def _check_safety_override(self, command: str) -> bool:
        """
        Check if safety override is valid for risky operations.
        
        Args:
            command: The command being executed
            
        Returns:
            True if operation is allowed, False otherwise
        """
        # Allow all operations in development environment
        if self._is_development_environment():
            return True
            
        # Non-destructive commands are always allowed
        if command not in self.DESTRUCTIVE_COMMANDS:
            return True
            
        # For destructive commands in non-dev environments, require safety override
        if not self.allow_risky_date:
            print("🚨 SAFETY ERROR: This tool contains destructive operations.")
            print(f"🚨 Current environment: {os.environ.get('FLASK_ENV', 'development')}")
            print("🚨 This command can permanently delete data.")
            print("")
            print("If you are absolutely certain you want to proceed in a non-development")
            print("environment, you must provide today's date as confirmation:")
            print("")
            today = datetime.now().strftime('%Y-%m-%d')
            print(f"  python developer_tool.py {command} --allow-risky {today}")
            print("")
            print("⚠️  WARNING: This bypasses safety checks and can cause data loss!")
            return False
            
        # Validate the provided date
        today = datetime.now().strftime('%Y-%m-%d')
        if self.allow_risky_date != today:
            print("🚨 SAFETY ERROR: Invalid safety override date.")
            print(f"🚨 You provided: {self.allow_risky_date}")
            print(f"🚨 Today's date is: {today}")
            print("")
            print("You must provide today's exact date to confirm you understand")
            print("the risks of running this destructive command.")
            return False
            
        # Show final warning
        print("⚠️  SAFETY OVERRIDE ACTIVATED ⚠️")
        print(f"⚠️  Environment: {os.environ.get('FLASK_ENV', 'development')}")
        print(f"⚠️  Command: {command}")
        print("⚠️  This operation may cause permanent data loss!")
        print("")
        
        # Require explicit confirmation for extra safety
        try:
            confirmation = input("Type 'I UNDERSTAND THE RISKS' to proceed: ")
            if confirmation != "I UNDERSTAND THE RISKS":
                print("🚨 Operation cancelled - confirmation not provided.")
                return False
        except (EOFError, KeyboardInterrupt):
            print("\n🚨 Operation cancelled by user.")
            return False
            
        print("⚠️  Proceeding with destructive operation...")
        return True
    
    def _require_safety_check(self, command: str) -> None:
        """
        Require safety check for destructive operations.
        Exits the program if safety check fails.
        """
        if not self._check_safety_override(command):
            print("🚨 Operation aborted for safety.")
            sys.exit(1)
        
    def reset_user_database(self) -> bool:
        """Reset the user database to empty state."""
        self._require_safety_check('reset-users')
        try:
            user_manager = UserManager()
            users_file = user_manager.users_file
            
            if users_file.exists():
                # Backup current file
                backup_file = users_file.with_suffix(f'.bak.{int(datetime.now().timestamp())}')
                shutil.copy2(users_file, backup_file)
                print(f"Backed up existing users to: {backup_file}")
                
                # Reset to empty
                user_manager._save_users({})
                print(f"✓ User database reset: {users_file}")
            else:
                print("User database file not found - creating empty one")
                user_manager._ensure_users_file()
                
            return True
        except Exception as e:
            print(f"✗ Error resetting user database: {e}")
            return False
    
    def reset_dashboard_database(self) -> bool:
        """Reset the dashboard job database to empty state."""
        self._require_safety_check('reset-dashboard')
        try:
            db_path = Path(self.config.LOG_DIR) / 'dashboard_jobs.sqlite'
            
            if db_path.exists():
                # Backup current file
                backup_file = db_path.with_suffix(f'.bak.{int(datetime.now().timestamp())}')
                shutil.copy2(db_path, backup_file)
                print(f"Backed up existing dashboard DB to: {backup_file}")
                
                # Reset database
                db_path.unlink()
                
            # Recreate empty database
            storage = DashboardJobStorage(str(db_path))
            print(f"✓ Dashboard database reset: {db_path}")
            return True
        except Exception as e:
            print(f"✗ Error resetting dashboard database: {e}")
            return False
    
    def reset_image_logs_database(self) -> bool:
        """Reset the image processing logs database to empty state."""
        self._require_safety_check('reset-logs')
        try:
            logger = SwatchLogger()
            db_path = logger.db_path
            
            if db_path.exists():
                # Backup current file
                backup_file = db_path.with_suffix(f'.bak.{int(datetime.now().timestamp())}')
                shutil.copy2(db_path, backup_file)
                print(f"Backed up existing logs DB to: {backup_file}")
                
                # Reset database
                db_path.unlink()
            
            # Recreate empty database
            logger._ensure_table()
            print(f"✓ Image logs database reset: {db_path}")
            return True
        except Exception as e:
            print(f"✗ Error resetting image logs database: {e}")
            return False
    
    def reset_all_databases(self) -> bool:
        """Reset all databases to empty state."""
        self._require_safety_check('reset-all')
        print("Resetting all databases...")
        success = True
        
        # Call internal methods directly to avoid double safety checks
        try:
            user_manager = UserManager()
            users_file = user_manager.users_file
            
            if users_file.exists():
                backup_file = users_file.with_suffix(f'.bak.{int(datetime.now().timestamp())}')
                shutil.copy2(users_file, backup_file)
                print(f"Backed up existing users to: {backup_file}")
                user_manager._save_users({})
                print(f"✓ User database reset: {users_file}")
            else:
                print("User database file not found - creating empty one")
                user_manager._ensure_users_file()
        except Exception as e:
            print(f"✗ Error resetting user database: {e}")
            success = False
        
        try:
            db_path = Path(self.config.LOG_DIR) / 'dashboard_jobs.sqlite'
            if db_path.exists():
                backup_file = db_path.with_suffix(f'.bak.{int(datetime.now().timestamp())}')
                shutil.copy2(db_path, backup_file)
                print(f"Backed up existing dashboard DB to: {backup_file}")
                db_path.unlink()
            storage = DashboardJobStorage(str(db_path))
            print(f"✓ Dashboard database reset: {db_path}")
        except Exception as e:
            print(f"✗ Error resetting dashboard database: {e}")
            success = False
        
        try:
            logger = SwatchLogger()
            db_path = logger.db_path
            if db_path.exists():
                backup_file = db_path.with_suffix(f'.bak.{int(datetime.now().timestamp())}')
                shutil.copy2(db_path, backup_file)
                print(f"Backed up existing logs DB to: {backup_file}")
                db_path.unlink()
            logger._ensure_table()
            print(f"✓ Image logs database reset: {db_path}")
        except Exception as e:
            print(f"✗ Error resetting image logs database: {e}")
            success = False
        
        if success:
            print("\n✓ All databases reset successfully")
        else:
            print("\n✗ Some database resets failed")
        return success
    
    def cleanup_files(self, include_outputs: bool = False) -> bool:
        """Clean up temporary files and directories."""
        self._require_safety_check('cleanup')
        try:
            cleaned_paths = []
            
            # Clean upload folder
            upload_folder = Path(self.config.UPLOAD_FOLDER)
            if upload_folder.exists():
                for file in upload_folder.rglob('*'):
                    if file.is_file():
                        file.unlink()
                        cleaned_paths.append(str(file))
                print(f"✓ Cleaned upload folder: {upload_folder}")
            
            # Clean output folder if requested
            if include_outputs:
                output_folder = Path(self.config.OUTPUT_FOLDER)
                if output_folder.exists():
                    for file in output_folder.rglob('*'):
                        if file.is_file():
                            file.unlink()
                            cleaned_paths.append(str(file))
                    print(f"✓ Cleaned output folder: {output_folder}")
            
            # Clean temporary Python files
            for pattern in ['**/__pycache__', '**/*.pyc', '**/*.pyo', '**/.pytest_cache']:
                for path in Path('.').rglob(pattern.split('/')[-1]):
                    if path.is_dir():
                        shutil.rmtree(path)
                        cleaned_paths.append(str(path))
                    elif path.is_file():
                        path.unlink()
                        cleaned_paths.append(str(path))
            
            print(f"✓ Cleaned {len(cleaned_paths)} files/directories")
            return True
        except Exception as e:
            print(f"✗ Error cleaning files: {e}")
            return False
    
    def show_configuration(self) -> Dict[str, Any]:
        """Display current configuration settings."""
        print("=== Current Configuration ===")
        
        # Environment info
        env_name = os.environ.get('FLASK_ENV', 'development')
        config_class = self.config.__class__.__name__
        print(f"Environment: {env_name}")
        print(f"Config Class: {config_class}")
        print()
        
        # Get configuration summary
        config_summary = self.config.get_summary()
        
        # Environment variables
        env_vars = {
            'FLASK_ENV': os.environ.get('FLASK_ENV'),
            'FLASK_DEBUG': os.environ.get('FLASK_DEBUG'),
            'FLASK_HOST': os.environ.get('FLASK_HOST'),
            'FLASK_PORT': os.environ.get('FLASK_PORT'),
            'FLASK_SECRET_KEY': '***SET***' if os.environ.get('FLASK_SECRET_KEY') else 'NOT SET',
            'LOG_DIR': os.environ.get('LOG_DIR'),
            'UPLOAD_FOLDER': os.environ.get('UPLOAD_FOLDER'),
            'OUTPUT_FOLDER': os.environ.get('OUTPUT_FOLDER'),
            'MAX_FILE_SIZE_MB': os.environ.get('MAX_FILE_SIZE_MB'),
            'CLI_TIMEOUT_SECS': os.environ.get('CLI_TIMEOUT_SECS'),
            'SEGMIND_API_KEY': '***SET***' if os.environ.get('SEGMIND_API_KEY') else 'NOT SET',
            'UNSECURED_LOGIN_EMAIL': os.environ.get('UNSECURED_LOGIN_EMAIL'),
            'BASE_URL': os.environ.get('BASE_URL'),
        }
        
        print("Environment Variables:")
        for key, value in env_vars.items():
            status = "✓" if value and value != 'NOT SET' else "✗"
            print(f"  {status} {key}: {value}")
        print()
        
        print("Computed Configuration:")
        for key, value in config_summary.items():
            print(f"  • {key}: {value}")
        print()
        
        # Directory status
        print("Directory Status:")
        directories = [
            ('Project Root', self.config.PROJECT_ROOT),
            ('Upload Folder', self.config.UPLOAD_FOLDER),
            ('Output Folder', self.config.OUTPUT_FOLDER),
            ('Log Directory', self.config.LOG_DIR),
        ]
        
        for name, path in directories:
            path_obj = Path(path)
            exists = path_obj.exists()
            status = "✓" if exists else "✗"
            size_info = ""
            if exists and path_obj.is_dir():
                file_count = len(list(path_obj.rglob('*')))
                size_info = f" ({file_count} files/dirs)"
            print(f"  {status} {name}: {path}{size_info}")
        
        return {
            'environment': env_name,
            'config_class': config_class,
            'env_vars': env_vars,
            'config_summary': config_summary,
            'directories': {name: str(path) for name, path in directories}
        }
    
    def health_check(self) -> Dict[str, Any]:
        """Perform comprehensive application health check."""
        print("=== Application Health Check ===")
        
        results = {
            'overall_status': 'healthy',
            'checks': {}
        }
        
        # Check configuration
        try:
            config_check = self.config.get_summary()
            results['checks']['configuration'] = {'status': 'ok', 'details': 'Configuration loaded successfully'}
        except Exception as e:
            results['checks']['configuration'] = {'status': 'error', 'details': str(e)}
            results['overall_status'] = 'unhealthy'
        
        # Check directories
        try:
            required_dirs = [
                self.config.UPLOAD_FOLDER,
                self.config.OUTPUT_FOLDER,
                self.config.LOG_DIR
            ]
            
            missing_dirs = []
            for dir_path in required_dirs:
                if not Path(dir_path).exists():
                    missing_dirs.append(dir_path)
            
            if missing_dirs:
                results['checks']['directories'] = {
                    'status': 'warning', 
                    'details': f'Missing directories: {missing_dirs}'
                }
            else:
                results['checks']['directories'] = {'status': 'ok', 'details': 'All required directories exist'}
        except Exception as e:
            results['checks']['directories'] = {'status': 'error', 'details': str(e)}
            results['overall_status'] = 'unhealthy'
        
        # Check databases
        try:
            # User database
            user_manager = UserManager()
            user_count = len(user_manager.list_users())
            
            # Dashboard database
            dashboard_db = Path(self.config.LOG_DIR) / 'dashboard_jobs.sqlite'
            dashboard_exists = dashboard_db.exists()
            
            # Image logs database
            logger = SwatchLogger()
            logs_exists = logger.db_path.exists()
            
            results['checks']['databases'] = {
                'status': 'ok',
                'details': {
                    'users': f'{user_count} users registered',
                    'dashboard': 'exists' if dashboard_exists else 'not created',
                    'image_logs': 'exists' if logs_exists else 'not created'
                }
            }
        except Exception as e:
            results['checks']['databases'] = {'status': 'error', 'details': str(e)}
            results['overall_status'] = 'unhealthy'
        
        # Check API key
        try:
            api_key = os.environ.get('SEGMIND_API_KEY')
            if api_key:
                results['checks']['api_key'] = {'status': 'ok', 'details': 'Segmind API key is set'}
            else:
                results['checks']['api_key'] = {'status': 'warning', 'details': 'Segmind API key not set (testing mode only)'}
        except Exception as e:
            results['checks']['api_key'] = {'status': 'error', 'details': str(e)}
        
        # Check Python dependencies
        try:
            import flask, sqlite3, pathlib
            results['checks']['dependencies'] = {'status': 'ok', 'details': 'Core dependencies available'}
        except ImportError as e:
            results['checks']['dependencies'] = {'status': 'error', 'details': f'Missing dependency: {e}'}
            results['overall_status'] = 'unhealthy'
        
        # Print results
        print(f"Overall Status: {results['overall_status'].upper()}")
        print()
        
        for check_name, check_result in results['checks'].items():
            status_symbol = {'ok': '✓', 'warning': '⚠', 'error': '✗'}[check_result['status']]
            print(f"{status_symbol} {check_name.title()}: {check_result['details']}")
        
        return results
    
    def list_recent_logs(self, limit: int = 20) -> List[Dict[str, Any]]:
        """Display recent image processing logs."""
        try:
            logger = SwatchLogger()
            
            # Get recent logs
            end_date = datetime.now().strftime('%Y-%m-%d')
            start_date = (datetime.now().replace(day=1)).strftime('%Y-%m-%d')
            
            logs = logger.fetch_logs(start_date, end_date)
            recent_logs = logs[-limit:] if len(logs) > limit else logs
            
            print(f"=== Recent Image Processing Logs (Last {len(recent_logs)}) ===")
            
            for log in reversed(recent_logs):
                status = "✓" if log['succeeded'] else "✗"
                timestamp = log['exec_datetime'][:19]  # Remove microseconds
                print(f"{status} {timestamp} | Batch: {log['batch_id']} | {log['output_file']}")
                if not log['succeeded'] and log['error_message']:
                    print(f"   Error: {log['error_message']}")
            
            return recent_logs
        except Exception as e:
            print(f"✗ Error fetching logs: {e}")
            return []
    
    def show_database_stats(self) -> Dict[str, Any]:
        """Show statistics about all databases."""
        print("=== Database Statistics ===")
        
        stats = {}
        
        try:
            # User database stats
            user_manager = UserManager()
            users = user_manager.list_users()
            user_stats = {
                'total_users': len(users),
                'admin_users': len([u for u in users if u.role == 'admin']),
                'active_users': len([u for u in users if u.is_active])
            }
            stats['users'] = user_stats
            print(f"Users: {user_stats['total_users']} total, {user_stats['admin_users']} admins, {user_stats['active_users']} active")
            
            # Dashboard database stats
            dashboard_db = Path(self.config.LOG_DIR) / 'dashboard_jobs.sqlite'
            if dashboard_db.exists():
                with sqlite3.connect(dashboard_db) as conn:
                    cursor = conn.execute("SELECT COUNT(*) FROM dashboard_jobs")
                    total_jobs = cursor.fetchone()[0]
                    
                    cursor = conn.execute("SELECT status, COUNT(*) FROM dashboard_jobs GROUP BY status")
                    status_counts = {row[0]: row[1] for row in cursor.fetchall()}
                    
                    stats['dashboard'] = {'total_jobs': total_jobs, 'by_status': status_counts}
                    print(f"Dashboard Jobs: {total_jobs} total")
                    for status, count in status_counts.items():
                        print(f"  - {status}: {count}")
            else:
                stats['dashboard'] = {'total_jobs': 0, 'by_status': {}}
                print("Dashboard Jobs: Database not found")
            
            # Image logs database stats
            logger = SwatchLogger()
            if logger.db_path.exists():
                with logger._get_db_connection() as conn:
                    cursor = conn.cursor()
                    cursor.execute("SELECT COUNT(*) FROM image_logs")
                    total_logs = cursor.fetchone()[0]
                    
                    cursor.execute("SELECT succeeded, COUNT(*) FROM image_logs GROUP BY succeeded")
                    success_counts = {('successful' if row[0] else 'failed'): row[1] for row in cursor.fetchall()}
                    
                    stats['image_logs'] = {'total_logs': total_logs, 'by_result': success_counts}
                    print(f"Image Logs: {total_logs} total")
                    for result, count in success_counts.items():
                        print(f"  - {result}: {count}")
            else:
                stats['image_logs'] = {'total_logs': 0, 'by_result': {}}
                print("Image Logs: Database not found")
                
        except Exception as e:
            print(f"✗ Error gathering database stats: {e}")
        
        return stats
    
    def create_dev_user(self, email: str, role: str = 'admin') -> bool:
        """Create a development user with specified role."""
        try:
            user_manager = UserManager()
            user = user_manager.create_user(email, role=role, is_active=True)
            print(f"✓ Created user: {email} (role: {role})")
            return True
        except Exception as e:
            print(f"✗ Error creating user: {e}")
            return False
    
    def validate_environment(self) -> bool:
        """Validate the development environment setup."""
        print("=== Environment Validation ===")
        
        issues = []
        
        # Check required environment variables for development
        required_vars = ['LOG_DIR']
        for var in required_vars:
            if not os.environ.get(var):
                issues.append(f"Missing required environment variable: {var}")
        
        # Check optional but recommended variables
        recommended_vars = {
            'SEGMIND_API_KEY': 'Set for production image generation',
            'UNSECURED_LOGIN_EMAIL': 'Set for development auto-login'
        }
        
        for var, description in recommended_vars.items():
            if not os.environ.get(var):
                print(f"⚠ Optional: {var} not set - {description}")
        
        # Check file permissions
        try:
            test_file = Path(self.config.LOG_DIR) / 'test_permissions.tmp'
            test_file.write_text('test')
            test_file.unlink()
        except Exception as e:
            issues.append(f"Cannot write to log directory: {e}")
        
        # Report results
        if issues:
            print("\n✗ Environment Issues Found:")
            for issue in issues:
                print(f"  - {issue}")
            return False
        else:
            print("✓ Environment validation passed")
            return True


def main():
    """Main CLI interface."""
    parser = argparse.ArgumentParser(
        description="Developer Administration Tool for Fabric Fusion Project",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python developer_tool.py reset-all              # Reset all databases (dev only)
  python developer_tool.py reset-users            # Reset only user database (dev only)
  python developer_tool.py show-config            # Display configuration (safe)
  python developer_tool.py health-check           # Run health diagnostics (safe)
  python developer_tool.py cleanup --include-outputs  # Clean all temp files (dev only)
  python developer_tool.py create-user admin@example.com --role admin  # Create user (safe)
  
  # For non-development environments (DANGEROUS):
  python developer_tool.py reset-all --allow-risky 2025-08-03
  python developer_tool.py cleanup --allow-risky 2025-08-03 --include-outputs
        """
    )
    
    parser.add_argument('command', choices=[
        'reset-all', 'reset-users', 'reset-dashboard', 'reset-logs',
        'show-config', 'health-check', 'cleanup', 'recent-logs', 
        'db-stats', 'create-user', 'validate-env'
    ], help='Command to execute')
    
    parser.add_argument('--include-outputs', action='store_true',
                       help='Include output files when cleaning up')
    
    parser.add_argument('--limit', type=int, default=20,
                       help='Number of recent logs to show (default: 20)')
    
    parser.add_argument('--role', choices=['user', 'admin'], default='admin',
                       help='Role for new user (default: admin)')
    
    parser.add_argument('--allow-risky', type=str, metavar='YYYY-MM-DD',
                       help='Allow destructive operations in non-dev environments (requires today\'s date)')
    
    parser.add_argument('email', nargs='?',
                       help='Email address for create-user command')
    
    args = parser.parse_args()
    
    # Initialize tool with safety override if provided
    tool = DeveloperTool(allow_risky_date=args.allow_risky)
    
    # Execute command
    try:
        if args.command == 'reset-all':
            success = tool.reset_all_databases()
            sys.exit(0 if success else 1)
            
        elif args.command == 'reset-users':
            success = tool.reset_user_database()
            sys.exit(0 if success else 1)
            
        elif args.command == 'reset-dashboard':
            success = tool.reset_dashboard_database()
            sys.exit(0 if success else 1)
            
        elif args.command == 'reset-logs':
            success = tool.reset_image_logs_database()
            sys.exit(0 if success else 1)
            
        elif args.command == 'show-config':
            tool.show_configuration()
            
        elif args.command == 'health-check':
            results = tool.health_check()
            sys.exit(0 if results['overall_status'] == 'healthy' else 1)
            
        elif args.command == 'cleanup':
            success = tool.cleanup_files(include_outputs=args.include_outputs)
            sys.exit(0 if success else 1)
            
        elif args.command == 'recent-logs':
            tool.list_recent_logs(limit=args.limit)
            
        elif args.command == 'db-stats':
            tool.show_database_stats()
            
        elif args.command == 'create-user':
            if not args.email:
                print("Error: Email address required for create-user command")
                sys.exit(1)
            success = tool.create_dev_user(args.email, role=args.role)
            sys.exit(0 if success else 1)
            
        elif args.command == 'validate-env':
            success = tool.validate_environment()
            sys.exit(0 if success else 1)
            
    except KeyboardInterrupt:
        print("\nOperation cancelled by user")
        sys.exit(1)
    except Exception as e:
        print(f"✗ Unexpected error: {e}")
        sys.exit(1)


if __name__ == '__main__':
    main()