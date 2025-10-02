# -*- coding: utf-8 -*-
"""
Internationalization (i18n) support for Jupyter Agent 2
Simple translation system with support for multiple languages
"""

import os
import json
from typing import Dict, Any, Optional

class I18n:
    def __init__(self, default_language: str = "en"):
        self.default_language = default_language
        self.current_language = default_language
        self.translations: Dict[str, Dict[str, Any]] = {}
        self.load_translations()
    
    def load_translations(self):
        """Load translation files from translations directory"""
        translations_dir = os.path.join(os.path.dirname(__file__), "translations")
        
        # Create translations directory if it doesn't exist
        if not os.path.exists(translations_dir):
            os.makedirs(translations_dir)
            self._create_default_translations(translations_dir)
        
        # Load all translation files
        for filename in os.listdir(translations_dir):
            if filename.endswith('.json'):
                lang_code = filename[:-5]  # Remove .json extension
                file_path = os.path.join(translations_dir, filename)
                try:
                    with open(file_path, 'r', encoding='utf-8') as f:
                        self.translations[lang_code] = json.load(f)
                except Exception as e:
                    print(f"Error loading translation file {filename}: {e}")
    
    def _create_default_translations(self, translations_dir: str):
        """Create default translation files"""
        
        # English translations
        en_translations = {
            "app": {
                "title": "DataLab",
                "subtitle": "AI-Powered Data Analysis Platform",
                "description": "Transform your data into insights with powerful AI assistance and collaborative workspace management."
            },
            "auth": {
                "login": {
                    "title": "Welcome Back!",
                    "subtitle": "Sign in to your account to continue",
                    "email_label": "Email",
                    "email_placeholder": "Enter your email",
                    "password_label": "Password", 
                    "password_placeholder": "Enter your password",
                    "submit_button": "Sign In",
                    "google_login": "Sign in with Google",
                    "forgot_password": "Forgot password?",
                    "no_account": "Don't have an account?",
                    "create_account": "Create account now"
                },
                "register": {
                    "title": "Create Account",
                    "subtitle": "Join DataLab and start analyzing data with AI",
                    "username_label": "Username",
                    "username_placeholder": "Choose a username",
                    "email_label": "Email",
                    "email_placeholder": "Enter your email",
                    "password_label": "Password",
                    "password_placeholder": "Choose a password (min 6 characters)",
                    "confirm_password_label": "Confirm Password",
                    "confirm_password_placeholder": "Confirm your password",
                    "submit_button": "Create Account",
                    "terms_text": "By creating an account, you agree to our",
                    "terms_link": "Terms of Service",
                    "privacy_link": "Privacy Policy",
                    "have_account": "Already have an account?",
                    "sign_in": "Sign in"
                }
            },
            "dashboard": {
                "title": "Dashboard",
                "workspaces": "Your Workspaces",
                "refresh": "Refresh",
                "new_workspace": "New Workspace",
                "new_workspace_desc": "Create a new workspace for your projects"
            },
            "workspace": {
                "create_first": "Create Your First Workspace",
                "create_first_desc": "Get started by creating a workspace for your projects",
                "new_workspace": "New Workspace",
                "new_workspace_desc": "Create a new workspace",
                "notebooks": "Notebooks in this workspace",
                "create_notebook": "Create New Notebook",
                "notebook_name": "Notebook Name",
                "notebook_placeholder": "My Analysis Notebook",
                "change_color": "Change Color",
                "color_updated": "Workspace color updated successfully!"
            },
            "common": {
                "cancel": "Cancel",
                "save": "Save",
                "delete": "Delete",
                "edit": "Edit",
                "close": "Close",
                "back": "Back",
                "next": "Next",
                "loading": "Loading...",
                "success": "Success",
                "error": "Error",
                "warning": "Warning"
            }
        }
        
        # Spanish translations
        es_translations = {
            "app": {
                "title": "DataLab",
                "subtitle": "Plataforma de Análisis de Datos con IA",
                "description": "Transforma tus datos en insights con potente asistencia de IA y gestión colaborativa de espacios de trabajo."
            },
            "auth": {
                "login": {
                    "title": "¡Bienvenido de vuelta!",
                    "subtitle": "Inicia sesión en tu cuenta para continuar",
                    "email_label": "Correo electrónico",
                    "email_placeholder": "Ingresa tu correo",
                    "password_label": "Contraseña",
                    "password_placeholder": "Ingresa tu contraseña",
                    "submit_button": "Iniciar Sesión",
                    "google_login": "Iniciar sesión con Google",
                    "forgot_password": "¿Olvidaste tu contraseña?",
                    "no_account": "¿No tienes cuenta?",
                    "create_account": "Crear cuenta ahora"
                },
                "register": {
                    "title": "Crear Cuenta",
                    "subtitle": "Únete a DataLab y comienza a analizar datos con IA",
                    "username_label": "Usuario",
                    "username_placeholder": "Elige un nombre de usuario",
                    "email_label": "Correo electrónico", 
                    "email_placeholder": "Ingresa tu correo",
                    "password_label": "Contraseña",
                    "password_placeholder": "Elige una contraseña (mín. 6 caracteres)",
                    "confirm_password_label": "Confirmar Contraseña",
                    "confirm_password_placeholder": "Confirma tu contraseña",
                    "submit_button": "Crear Cuenta",
                    "terms_text": "Al crear una cuenta, aceptas nuestros",
                    "terms_link": "Términos de Servicio",
                    "privacy_link": "Política de Privacidad",
                    "have_account": "¿Ya tienes cuenta?",
                    "sign_in": "Iniciar sesión"
                }
            },
            "dashboard": {
                "title": "Panel de Control",
                "workspaces": "Tus Espacios de Trabajo",
                "refresh": "Actualizar",
                "new_workspace": "Nuevo Espacio",
                "new_workspace_desc": "Crear un nuevo espacio de trabajo para tus proyectos"
            },
            "workspace": {
                "create_first": "Crea Tu Primer Espacio de Trabajo",
                "create_first_desc": "Comienza creando un espacio de trabajo para tus proyectos",
                "new_workspace": "Nuevo Espacio de Trabajo",
                "new_workspace_desc": "Crear un nuevo espacio de trabajo",
                "notebooks": "Notebooks en este espacio de trabajo",
                "create_notebook": "Crear Nuevo Notebook",
                "notebook_name": "Nombre del Notebook",
                "notebook_placeholder": "Mi Análisis de Datos",
                "change_color": "Cambiar Color",
                "color_updated": "¡Color del espacio de trabajo actualizado correctamente!"
            },
            "common": {
                "cancel": "Cancelar",
                "save": "Guardar",
                "delete": "Eliminar",
                "edit": "Editar",
                "close": "Cerrar",
                "back": "Atrás",
                "next": "Siguiente",
                "loading": "Cargando...",
                "success": "Éxito",
                "error": "Error",
                "warning": "Advertencia"
            }
        }
        
        # Portuguese translations
        pt_translations = {
            "app": {
                "title": "DataLab",
                "subtitle": "Plataforma de Análise de Dados com IA",
                "description": "Transforme seus dados em insights com assistência poderosa de IA e gerenciamento colaborativo de espaços de trabalho."
            },
            "auth": {
                "login": {
                    "title": "Bem-vindo de volta!",
                    "subtitle": "Entre na sua conta para continuar",
                    "email_label": "E-mail",
                    "email_placeholder": "Digite seu e-mail",
                    "password_label": "Senha",
                    "password_placeholder": "Digite sua senha",
                    "submit_button": "Entrar",
                    "google_login": "Entrar com Google",
                    "forgot_password": "Esqueceu a senha?",
                    "no_account": "Não tem conta?",
                    "create_account": "Criar conta agora"
                },
                "register": {
                    "title": "Criar Conta",
                    "subtitle": "Junte-se ao DataLab e comece a analisar dados com IA",
                    "username_label": "Usuário",
                    "username_placeholder": "Escolha um nome de usuário",
                    "email_label": "E-mail",
                    "email_placeholder": "Digite seu e-mail",
                    "password_label": "Senha",
                    "password_placeholder": "Escolha uma senha (mín. 6 caracteres)",
                    "confirm_password_label": "Confirmar Senha",
                    "confirm_password_placeholder": "Confirme sua senha",
                    "submit_button": "Criar Conta",
                    "terms_text": "Ao criar uma conta, você concorda com nossos",
                    "terms_link": "Termos de Serviço",
                    "privacy_link": "Política de Privacidade",
                    "have_account": "Já tem conta?",
                    "sign_in": "Entrar"
                }
            },
            "dashboard": {
                "title": "Painel de Controle",
                "workspaces": "Seus Espaços de Trabalho",
                "refresh": "Atualizar",
                "new_workspace": "Novo Espaço",
                "new_workspace_desc": "Criar um novo espaço de trabalho para seus projetos"
            },
            "workspace": {
                "create_first": "Crie Seu Primeiro Espaço de Trabalho",
                "create_first_desc": "Comece criando um espaço de trabalho para seus projetos",
                "new_workspace": "Novo Espaço de Trabalho",
                "new_workspace_desc": "Criar um novo espaço de trabalho",
                "notebooks": "Notebooks neste espaço de trabalho",
                "create_notebook": "Criar Novo Notebook",
                "notebook_name": "Nome do Notebook",
                "notebook_placeholder": "Minha Análise de Dados",
                "change_color": "Mudar Cor",
                "color_updated": "Cor do espaço de trabalho atualizada com sucesso!"
            },
            "common": {
                "cancel": "Cancelar",
                "save": "Salvar",
                "delete": "Excluir",
                "edit": "Editar",
                "close": "Fechar",
                "back": "Voltar",
                "next": "Próximo",
                "loading": "Carregando...",
                "success": "Sucesso",
                "error": "Erro",
                "warning": "Aviso"
            }
        }
        
        # Save translation files
        for lang, translations in [("en", en_translations), ("es", es_translations), ("pt", pt_translations)]:
            file_path = os.path.join(translations_dir, f"{lang}.json")
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(translations, f, indent=2, ensure_ascii=False)
    
    def set_language(self, language: str):
        """Set the current language"""
        if language in self.translations:
            self.current_language = language
        else:
            print(f"Language '{language}' not supported, using default: {self.default_language}")
            self.current_language = self.default_language
    
    def get(self, key: str, **kwargs) -> str:
        """Get translated text by key with optional formatting"""
        keys = key.split('.')
        
        # Try current language first
        text = self._get_nested_value(self.translations.get(self.current_language, {}), keys)
        
        # Fallback to default language if not found
        if text is None and self.current_language != self.default_language:
            text = self._get_nested_value(self.translations.get(self.default_language, {}), keys)
        
        # Final fallback to key itself
        if text is None:
            text = key
        
        # Format with provided kwargs
        if kwargs:
            try:
                text = text.format(**kwargs)
            except (KeyError, ValueError):
                pass  # Return unformatted text if formatting fails
        
        return text
    
    def _get_nested_value(self, dictionary: Dict[str, Any], keys: list) -> Optional[str]:
        """Get nested value from dictionary using list of keys"""
        current = dictionary
        for key in keys:
            if isinstance(current, dict) and key in current:
                current = current[key]
            else:
                return None
        return current if isinstance(current, str) else None
    
    def get_available_languages(self) -> list:
        """Get list of available language codes"""
        return list(self.translations.keys())
    
    def get_language_name(self, lang_code: str) -> str:
        """Get human-readable language name"""
        names = {
            "en": "English",
            "es": "Español", 
            "pt": "Português",
            "fr": "Français",
            "de": "Deutsch",
            "it": "Italiano",
            "ja": "日本語",
            "ko": "한국어",
            "zh": "中文"
        }
        return names.get(lang_code, lang_code.upper())

# Global i18n instance
i18n = I18n()

# Convenience function for easy access
def t(key: str, **kwargs) -> str:
    """Shorthand function to get translated text"""
    return i18n.get(key, **kwargs)

def set_language(language: str):
    """Shorthand function to set language"""
    i18n.set_language(language)

def get_available_languages() -> list:
    """Get available languages"""
    return i18n.get_available_languages()