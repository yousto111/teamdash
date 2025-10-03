from datetime import datetime

def user_doc(email:str, name:str, role:str="member"):
    return {
        "email": email.lower(),
        "name": name,
        "role": role,  # owner | admin | member | viewer
        "password_hash": "",
        "created_at": datetime.utcnow(),
        "active": True
    }