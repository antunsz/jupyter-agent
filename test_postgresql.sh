#!/bin/bash

# Test script for PostgreSQL integration
# Demonstrates the complete PostgreSQL setup and migration

set -e  # Exit on error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

print_header() {
    echo -e "${BLUE}============================================${NC}"
    echo -e "${BLUE}   🐘 PostgreSQL Integration Test${NC}"
    echo -e "${BLUE}   Jupyter Agent 2${NC}"
    echo -e "${BLUE}============================================${NC}"
    echo
}

print_step() {
    echo -e "${YELLOW}📋 $1${NC}"
}

print_success() {
    echo -e "${GREEN}✅ $1${NC}"
}

print_error() {
    echo -e "${RED}❌ $1${NC}"
}

print_info() {
    echo -e "${BLUE}ℹ️  $1${NC}"
}

# Check prerequisites
check_prerequisites() {
    print_step "Checking prerequisites..."
    
    if ! command -v docker &> /dev/null; then
        print_error "Docker not found. Please install Docker."
        exit 1
    fi
    
    if ! command -v docker-compose &> /dev/null; then
        print_error "Docker Compose not found. Please install Docker Compose."
        exit 1
    fi
    
    print_success "Prerequisites checked"
}

# Stop existing containers
cleanup() {
    print_step "Cleaning up existing containers..."
    docker-compose down -v 2>/dev/null || true
    print_success "Cleanup completed"
}

# Test PostgreSQL service
test_postgres() {
    print_step "Testing PostgreSQL service..."
    
    # Start only PostgreSQL
    print_info "Starting PostgreSQL container..."
    docker-compose up postgres -d
    
    # Wait for PostgreSQL to be ready
    print_info "Waiting for PostgreSQL to be ready..."
    timeout=60
    while [ $timeout -gt 0 ]; do
        if docker-compose exec -T postgres pg_isready -U jupyter_user -d jupyter_agent >/dev/null 2>&1; then
            break
        fi
        sleep 2
        timeout=$((timeout-2))
    done
    
    if [ $timeout -le 0 ]; then
        print_error "PostgreSQL failed to start within 60 seconds"
        docker-compose logs postgres
        exit 1
    fi
    
    print_success "PostgreSQL is ready"
    
    # Test database connection
    print_info "Testing database connection..."
    docker-compose exec -T postgres psql -U jupyter_user -d jupyter_agent -c "SELECT version();" >/dev/null 2>&1
    print_success "Database connection successful"
    
    # Check tables
    print_info "Checking database schema..."
    tables=$(docker-compose exec -T postgres psql -U jupyter_user -d jupyter_agent -t -c "SELECT count(*) FROM information_schema.tables WHERE table_schema='public';")
    if [ "$(echo $tables | tr -d ' ')" -gt 0 ]; then
        print_success "Database schema initialized"
    else
        print_error "Database schema not found"
        exit 1
    fi
}

# Test migration (if JSON data exists)
test_migration() {
    print_step "Testing data migration..."
    
    if [ -d "user_data" ] && [ "$(ls -A user_data 2>/dev/null)" ]; then
        print_info "Found existing JSON data, testing migration..."
        
        # Build the application image if needed
        docker-compose build jupyter-agent >/dev/null 2>&1
        
        # Run migration
        if docker-compose exec -T jupyter-agent python migrate_json_to_db.py --dry-run >/dev/null 2>&1; then
            print_success "Migration script is working"
        else
            print_error "Migration script failed"
            return 1
        fi
    else
        print_info "No existing JSON data found, skipping migration test"
    fi
}

# Test full application
test_application() {
    print_step "Testing full application..."
    
    # Start all services
    print_info "Starting all services..."
    docker-compose up -d
    
    # Wait for application to be ready
    print_info "Waiting for application to be ready..."
    timeout=120
    while [ $timeout -gt 0 ]; do
        if curl -f http://localhost:7860/ >/dev/null 2>&1; then
            break
        fi
        sleep 3
        timeout=$((timeout-3))
    done
    
    if [ $timeout -le 0 ]; then
        print_error "Application failed to start within 120 seconds"
        docker-compose logs jupyter-agent
        exit 1
    fi
    
    print_success "Application is ready"
    print_info "Application available at: http://localhost:7860"
}

# Test database operations
test_database_operations() {
    print_step "Testing database operations..."
    
    # Test basic queries
    print_info "Testing user table..."
    docker-compose exec -T postgres psql -U jupyter_user -d jupyter_agent -c "SELECT count(*) FROM users;" >/dev/null 2>&1
    print_success "User table accessible"
    
    print_info "Testing workspaces table..."
    docker-compose exec -T postgres psql -U jupyter_user -d jupyter_agent -c "SELECT count(*) FROM workspaces;" >/dev/null 2>&1
    print_success "Workspaces table accessible"
    
    print_info "Testing notebooks table..."
    docker-compose exec -T postgres psql -U jupyter_user -d jupyter_agent -c "SELECT count(*) FROM notebooks;" >/dev/null 2>&1
    print_success "Notebooks table accessible"
    
    print_info "Testing credentials table..."
    docker-compose exec -T postgres psql -U jupyter_user -d jupyter_agent -c "SELECT count(*) FROM user_credentials;" >/dev/null 2>&1
    print_success "Credentials table accessible"
    
    print_info "Testing sessions table..."
    docker-compose exec -T postgres psql -U jupyter_user -d jupyter_agent -c "SELECT count(*) FROM sessions;" >/dev/null 2>&1
    print_success "Sessions table accessible"
}

# Show final status
show_status() {
    print_step "Final status..."
    
    echo
    echo -e "${GREEN}🎉 PostgreSQL Integration Test COMPLETED!${NC}"
    echo
    echo -e "${BLUE}📊 Services Status:${NC}"
    docker-compose ps
    echo
    echo -e "${BLUE}🔍 Database Info:${NC}"
    echo "  Database: jupyter_agent"
    echo "  User: jupyter_user"
    echo "  Host: localhost:5432"
    echo
    echo -e "${BLUE}🌐 Application:${NC}"
    echo "  URL: http://localhost:7860"
    echo
    echo -e "${BLUE}📝 Useful Commands:${NC}"
    echo "  View logs: docker-compose logs -f"
    echo "  Stop services: docker-compose down"
    echo "  Database shell: docker-compose exec postgres psql -U jupyter_user -d jupyter_agent"
    echo "  Application shell: docker-compose exec jupyter-agent bash"
    echo
    echo -e "${GREEN}✨ Ready for development!${NC}"
}

# Main execution
main() {
    print_header
    
    check_prerequisites
    cleanup
    test_postgres
    test_migration
    test_application
    test_database_operations
    show_status
}

# Handle interrupts
trap 'echo -e "\n${RED}Test interrupted${NC}"; exit 1' INT TERM

# Run main function
main "$@"
