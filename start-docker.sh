#!/bin/bash

# Jupyter Agent 2 - Docker Startup Script
# Este script facilita a execução do projeto com Docker

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Functions
print_header() {
    echo -e "${BLUE}"
    echo "🐳 ================================="
    echo "   Jupyter Agent 2 - Docker Setup"
    echo "================================="
    echo -e "${NC}"
}

print_success() {
    echo -e "${GREEN}✅ $1${NC}"
}

print_warning() {
    echo -e "${YELLOW}⚠️  $1${NC}"
}

print_error() {
    echo -e "${RED}❌ $1${NC}"
}

print_info() {
    echo -e "${BLUE}ℹ️  $1${NC}"
}

# Check if Docker is installed
check_docker() {
    if ! command -v docker &> /dev/null; then
        print_error "Docker não está instalado!"
        echo "Instale Docker em: https://docs.docker.com/get-docker/"
        exit 1
    fi
    
    if ! command -v docker-compose &> /dev/null; then
        print_error "Docker Compose não está instalado!"
        echo "Instale Docker Compose em: https://docs.docker.com/compose/install/"
        exit 1
    fi
    
    print_success "Docker e Docker Compose encontrados"
}

# Check if Docker daemon is running
check_docker_daemon() {
    if ! docker info &> /dev/null; then
        print_error "Docker daemon não está rodando!"
        echo "Inicie o Docker Desktop ou o serviço Docker"
        exit 1
    fi
    
    print_success "Docker daemon está rodando"
}

# Create necessary directories
setup_directories() {
    print_info "Criando diretórios necessários..."
    
    mkdir -p user_data/workspaces
    mkdir -p tmp
    
    # Set permissions for the Docker user (uid 1000)
    if [[ "$OSTYPE" != "msys" ]] && [[ "$OSTYPE" != "win32" ]]; then
        sudo chown -R 1000:1000 user_data tmp 2>/dev/null || {
            print_warning "Não foi possível ajustar permissões. Pode ser necessário executar como sudo."
        }
    fi
    
    print_success "Diretórios configurados"
}

# Check for environment file
check_env_file() {
    if [[ ! -f jupyter-agent/.env ]]; then
        if [[ -f jupyter-agent/.env.example ]]; then
            print_info "Criando arquivo .env a partir do example..."
            cp jupyter-agent/.env.example jupyter-agent/.env
            print_warning "Configure suas API keys no arquivo jupyter-agent/.env"
        else
            print_info "Arquivo .env não encontrado, usando configurações padrão"
        fi
    else
        print_success "Arquivo .env encontrado em jupyter-agent/"
    fi
}

# Main execution
main() {
    print_header
    
    # Verificações
    check_docker
    check_docker_daemon
    setup_directories
    check_env_file
    
    # Pergunta ao usuário o que fazer
    echo ""
    echo "Escolha uma opção:"
    echo "1) 🚀 Iniciar (docker-compose up -d)"
    echo "2) 🔨 Build e Iniciar (docker-compose up --build -d)"
    echo "3) 📊 Ver Status (docker-compose ps)"
    echo "4) 📝 Ver Logs (docker-compose logs -f)"
    echo "5) 🛑 Parar (docker-compose down)"
    echo "6) 🗑️  Limpar Tudo (docker-compose down -v --rmi all)"
    echo ""
    read -p "Digite sua escolha (1-6): " choice
    
    case $choice in
        1)
            print_info "Iniciando Jupyter Agent 2..."
            docker-compose up -d
            print_success "Jupyter Agent 2 iniciado!"
            print_info "Acesse: http://localhost:7860"
            ;;
        2)
            print_info "Fazendo build e iniciando..."
            docker-compose up --build -d
            print_success "Jupyter Agent 2 iniciado com build!"
            print_info "Acesse: http://localhost:7860"
            ;;
        3)
            print_info "Status dos containers:"
            docker-compose ps
            ;;
        4)
            print_info "Mostrando logs (Ctrl+C para sair):"
            docker-compose logs -f
            ;;
        5)
            print_info "Parando containers..."
            docker-compose down
            print_success "Containers parados"
            ;;
        6)
            print_warning "Isto irá remover TODOS os containers, imagens e volumes!"
            read -p "Tem certeza? (y/N): " confirm
            if [[ $confirm == [yY] ]]; then
                print_info "Limpando tudo..."
                docker-compose down -v --rmi all
                print_success "Tudo limpo!"
            else
                print_info "Operação cancelada"
            fi
            ;;
        *)
            print_error "Opção inválida!"
            exit 1
            ;;
    esac
    
    echo ""
    print_info "Para ver este menu novamente, execute: ./start-docker.sh"
}

# Execute main function
main "$@"
