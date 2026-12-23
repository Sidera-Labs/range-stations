# Three NightBite server functions (simplified). Which one can be tricked with SQL injection?

def find_vendor(db, name):
    return db.execute("SELECT * FROM vendors WHERE name = ?", (name,))

def find_order(db, order_id):
    return db.execute("SELECT * FROM orders WHERE id = " + order_id)

def vendor_menu(db, vendor_id):
    return db.execute("SELECT item, price FROM menu WHERE vendor_id = ?", (vendor_id,))
