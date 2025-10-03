from datetime import datetime

def lead_doc(row:dict):
    return {
        "name": row.get("name",""),
        "phone": row.get("phone",""),
        "email": row.get("email_found",""),
        "website": row.get("website",""),
        "city": row.get("city",""),
        "country": row.get("country",""),
        "status": row.get("status","pending"),
        "last_contacted_at": row.get("last_contacted_at",""),
        "notes": row.get("notes",""),
        "created_at": datetime.utcnow()
    }