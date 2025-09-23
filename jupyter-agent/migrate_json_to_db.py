#!/usr/bin/env python3
"""
Migration script to convert JSON data to PostgreSQL
Migrates existing user_data JSON files to the new database structure
"""
import os
import json
import uuid
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Any
import argparse

# Import our database components
from database import DatabaseManager, get_db_manager
from models import User, Workspace, Notebook, UserCredential, Session

# Setup logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


class JSONMigrator:
    """Handles migration from JSON files to PostgreSQL database"""
    
    def __init__(self, json_data_dir: str = "../user_data", database_url: str = None):
        """Initialize migrator with JSON data directory and database URL"""
        self.json_data_dir = Path(json_data_dir)
        self.db_manager = DatabaseManager(database_url) if database_url else get_db_manager()
        
        # Track migration statistics
        self.stats = {
            'users': {'migrated': 0, 'skipped': 0, 'errors': 0},
            'sessions': {'migrated': 0, 'skipped': 0, 'errors': 0},
            'workspaces': {'migrated': 0, 'skipped': 0, 'errors': 0},
            'notebooks': {'migrated': 0, 'skipped': 0, 'errors': 0},
            'credentials': {'migrated': 0, 'skipped': 0, 'errors': 0}
        }
    
    def load_json_file(self, filename: str) -> Dict[str, Any]:
        """Load JSON file safely"""
        file_path = self.json_data_dir / filename
        if not file_path.exists():
            logger.warning(f"JSON file not found: {file_path}")
            return {}
        
        try:
            with open(file_path, 'r') as f:
                return json.load(f)
        except (json.JSONDecodeError, FileNotFoundError) as e:
            logger.error(f"Error loading {filename}: {e}")
            return {}
    
    def migrate_users(self) -> None:
        """Migrate users from users.json"""
        logger.info("Migrating users...")
        users_data = self.load_json_file("users.json")
        
        for username, user_info in users_data.items():
            try:
                # Check if user already exists
                existing_user = self.db_manager.get_user_by_username(username)
                if existing_user:
                    logger.info(f"User '{username}' already exists, skipping")
                    self.stats['users']['skipped'] += 1
                    continue
                
                # Parse datetime
                created_at = datetime.fromisoformat(user_info['created_at'])
                last_login = None
                if user_info.get('last_login'):
                    last_login = datetime.fromisoformat(user_info['last_login'])
                
                # Create user directly in database
                with self.db_manager.get_session() as session:
                    user = User(
                        username=username,
                        password_hash=user_info['password_hash'],
                        created_at=created_at,
                        last_login=last_login,
                        is_active=user_info.get('is_active', True)
                    )
                    session.add(user)
                    session.flush()
                    
                    logger.info(f"Migrated user: {username}")
                    self.stats['users']['migrated'] += 1
                    
            except Exception as e:
                logger.error(f"Error migrating user '{username}': {e}")
                self.stats['users']['errors'] += 1
    
    def migrate_workspaces(self) -> None:
        """Migrate workspaces from workspaces.json"""
        logger.info("Migrating workspaces...")
        workspaces_data = self.load_json_file("workspaces.json")
        
        for workspace_id, workspace_info in workspaces_data.items():
            try:
                # Check if workspace already exists
                existing_workspace = self.db_manager.get_workspace_by_id(workspace_id)
                if existing_workspace:
                    logger.info(f"Workspace '{workspace_id}' already exists, skipping")
                    self.stats['workspaces']['skipped'] += 1
                    continue
                
                # Get user for this workspace
                owner_username = workspace_info['owner']
                user = self.db_manager.get_user_by_username(owner_username)
                if not user:
                    logger.error(f"User '{owner_username}' not found for workspace '{workspace_id}'")
                    self.stats['workspaces']['errors'] += 1
                    continue
                
                # Parse datetimes
                created_at = datetime.fromisoformat(workspace_info['created_at'])
                updated_at = datetime.fromisoformat(workspace_info['updated_at'])
                
                # Create workspace
                with self.db_manager.get_session() as session:
                    workspace = Workspace(
                        id=uuid.UUID(workspace_id),
                        name=workspace_info['name'],
                        description=workspace_info.get('description', ''),
                        owner_id=user.id,
                        owner_username=owner_username,
                        created_at=created_at,
                        updated_at=updated_at
                    )
                    session.add(workspace)
                    
                    logger.info(f"Migrated workspace: {workspace_info['name']} ({workspace_id})")
                    self.stats['workspaces']['migrated'] += 1
                    
            except Exception as e:
                logger.error(f"Error migrating workspace '{workspace_id}': {e}")
                self.stats['workspaces']['errors'] += 1
    
    def migrate_notebooks(self) -> None:
        """Migrate notebooks from notebooks.json"""
        logger.info("Migrating notebooks...")
        notebooks_data = self.load_json_file("notebooks.json")
        
        for notebook_id, notebook_info in notebooks_data.items():
            try:
                # Check if notebook already exists
                existing_notebook = self.db_manager.get_notebook_by_id(notebook_id)
                if existing_notebook:
                    logger.info(f"Notebook '{notebook_id}' already exists, skipping")
                    self.stats['notebooks']['skipped'] += 1
                    continue
                
                # Check if workspace exists
                workspace_id = notebook_info['workspace_id']
                workspace = self.db_manager.get_workspace_by_id(workspace_id)
                if not workspace:
                    logger.error(f"Workspace '{workspace_id}' not found for notebook '{notebook_id}'")
                    self.stats['notebooks']['errors'] += 1
                    continue
                
                # Parse datetimes
                created_at = datetime.fromisoformat(notebook_info['created_at'])
                updated_at = datetime.fromisoformat(notebook_info['updated_at'])
                last_accessed = None
                if notebook_info.get('last_accessed'):
                    last_accessed = datetime.fromisoformat(notebook_info['last_accessed'])
                
                # Create notebook
                with self.db_manager.get_session() as session:
                    notebook = Notebook(
                        id=uuid.UUID(notebook_id),
                        name=notebook_info['name'],
                        workspace_id=uuid.UUID(workspace_id),
                        file_path=notebook_info['file_path'],
                        created_at=created_at,
                        updated_at=updated_at,
                        last_accessed=last_accessed
                    )
                    session.add(notebook)
                    
                    logger.info(f"Migrated notebook: {notebook_info['name']} ({notebook_id})")
                    self.stats['notebooks']['migrated'] += 1
                    
            except Exception as e:
                logger.error(f"Error migrating notebook '{notebook_id}': {e}")
                self.stats['notebooks']['errors'] += 1
    
    def migrate_sessions(self) -> None:
        """Migrate active sessions from sessions.json"""
        logger.info("Migrating sessions...")
        sessions_data = self.load_json_file("sessions.json")
        
        for session_token, session_info in sessions_data.items():
            try:
                # Check if session already exists
                existing_session = self.db_manager.get_session(session_token)
                if existing_session:
                    logger.info(f"Session '{session_token[:16]}...' already exists, skipping")
                    self.stats['sessions']['skipped'] += 1
                    continue
                
                # Check if user exists
                username = session_info['username']
                user = self.db_manager.get_user_by_username(username)
                if not user:
                    logger.error(f"User '{username}' not found for session '{session_token[:16]}...'")
                    self.stats['sessions']['errors'] += 1
                    continue
                
                # Parse datetimes
                created_at = datetime.fromisoformat(session_info['created_at'])
                expires_at = datetime.fromisoformat(session_info['expires_at'])
                last_activity = datetime.fromisoformat(session_info['last_activity'])
                
                # Skip expired sessions
                if expires_at < datetime.now():
                    logger.info(f"Session '{session_token[:16]}...' is expired, skipping")
                    self.stats['sessions']['skipped'] += 1
                    continue
                
                # Create session
                with self.db_manager.get_session() as session:
                    session_model = Session(
                        session_token=session_token,
                        user_id=user.id,
                        username=username,
                        created_at=created_at,
                        expires_at=expires_at,
                        last_activity=last_activity
                    )
                    session.add(session_model)
                    
                    logger.info(f"Migrated session for user: {username}")
                    self.stats['sessions']['migrated'] += 1
                    
            except Exception as e:
                logger.error(f"Error migrating session '{session_token[:16]}...': {e}")
                self.stats['sessions']['errors'] += 1
    
    def migrate_credentials(self) -> None:
        """Migrate user credentials from credentials.json if it exists"""
        logger.info("Migrating user credentials...")
        credentials_data = self.load_json_file("credentials.json")
        
        if not credentials_data:
            logger.info("No credentials.json found or file is empty, skipping credentials migration")
            return
        
        for credential_id, cred_info in credentials_data.items():
            try:
                # Check if credential already exists
                existing_cred = self.db_manager.get_user_credential_by_id(credential_id)
                if existing_cred:
                    logger.info(f"Credential '{credential_id}' already exists, skipping")
                    self.stats['credentials']['skipped'] += 1
                    continue
                
                # Get user for this credential (assuming username is stored in credential)
                # Note: This assumes credentials have user info - may need adjustment
                username = cred_info.get('username')  # This might not exist in current structure
                if not username:
                    logger.warning(f"Credential '{credential_id}' has no username, skipping")
                    self.stats['credentials']['skipped'] += 1
                    continue
                
                user = self.db_manager.get_user_by_username(username)
                if not user:
                    logger.error(f"User '{username}' not found for credential '{credential_id}'")
                    self.stats['credentials']['errors'] += 1
                    continue
                
                # Parse datetimes
                created_at = datetime.fromisoformat(cred_info['created_at'])
                updated_at = datetime.fromisoformat(cred_info['updated_at'])
                
                # Create credential
                with self.db_manager.get_session() as session:
                    credential = UserCredential(
                        id=uuid.UUID(credential_id),
                        user_id=user.id,
                        name=cred_info['name'],
                        provider=cred_info['provider'],
                        api_key=cred_info['api_key'],
                        base_url=cred_info.get('base_url'),
                        is_default=cred_info.get('is_default', False),
                        created_at=created_at,
                        updated_at=updated_at
                    )
                    session.add(credential)
                    
                    logger.info(f"Migrated credential: {cred_info['name']} for {username}")
                    self.stats['credentials']['migrated'] += 1
                    
            except Exception as e:
                logger.error(f"Error migrating credential '{credential_id}': {e}")
                self.stats['credentials']['errors'] += 1
    
    def run_migration(self, dry_run: bool = False) -> None:
        """Run complete migration process"""
        if dry_run:
            logger.info("=== DRY RUN MODE - No changes will be made ===")
            return
        
        logger.info("Starting JSON to PostgreSQL migration...")
        
        try:
            # Migrate in dependency order
            self.migrate_users()
            self.migrate_workspaces() 
            self.migrate_notebooks()
            self.migrate_sessions()
            self.migrate_credentials()
            
            # Print statistics
            logger.info("\n=== MIGRATION STATISTICS ===")
            for entity_type, stats in self.stats.items():
                logger.info(f"{entity_type.upper()}: {stats['migrated']} migrated, {stats['skipped']} skipped, {stats['errors']} errors")
            
            total_migrated = sum(stats['migrated'] for stats in self.stats.values())
            total_errors = sum(stats['errors'] for stats in self.stats.values())
            
            logger.info(f"\nTOTAL: {total_migrated} entities migrated, {total_errors} errors")
            
            if total_errors == 0:
                logger.info("✅ Migration completed successfully!")
            else:
                logger.warning(f"⚠️ Migration completed with {total_errors} errors")
                
        except Exception as e:
            logger.error(f"Migration failed: {e}")
            raise
    
    def backup_json_files(self) -> None:
        """Create backup of original JSON files"""
        backup_dir = self.json_data_dir / "backup_pre_migration"
        backup_dir.mkdir(exist_ok=True)
        
        json_files = ["users.json", "sessions.json", "workspaces.json", "notebooks.json", "credentials.json"]
        
        for filename in json_files:
            source = self.json_data_dir / filename
            if source.exists():
                backup = backup_dir / filename
                import shutil
                shutil.copy2(source, backup)
                logger.info(f"Backed up {filename} to {backup}")


def main():
    """Main migration script entry point"""
    parser = argparse.ArgumentParser(description="Migrate JSON data to PostgreSQL")
    parser.add_argument("--json-dir", default="../user_data", help="Path to JSON data directory")
    parser.add_argument("--database-url", help="Database URL (uses environment if not specified)")
    parser.add_argument("--dry-run", action="store_true", help="Show what would be migrated without making changes")
    parser.add_argument("--backup", action="store_true", help="Create backup of JSON files before migration")
    
    args = parser.parse_args()
    
    # Initialize migrator
    migrator = JSONMigrator(args.json_dir, args.database_url)
    
    # Create backup if requested
    if args.backup:
        migrator.backup_json_files()
    
    # Run migration
    migrator.run_migration(args.dry_run)


if __name__ == "__main__":
    main()
