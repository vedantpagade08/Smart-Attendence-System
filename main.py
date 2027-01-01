from faceattend.ui.login_window import LoginWindow
from faceattend.ui.admin_app import AdminApp

def start_admin():
    app = AdminApp()
    app.run()

if __name__ == "__main__":
    login = LoginWindow(on_success=start_admin)
    login.run()