# Range Lab grade portal API. A signed-in student is "current_user".

def my_profile(current_user):
    return db.get_profile(current_user.id)

def view_grades(current_user, student_id):
    return db.get_grades(student_id)          # student_id comes from the web address: /grades?student_id=1042

def change_password(current_user, new_password):
    db.set_password(current_user.id, new_password)
