
from flask import Flask, request, jsonify
import mysql.connector

app = Flask(__name__)

# DATABASE CONNECTION
def connect_db():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="YOUR_MYSQL_PASSWORD",
        database="smart_inventory"
    )


# 1. DASHBOARD API
@app.route('/dashboard', methods=['GET'])
def dashboard():

    db = connect_db()
    cursor = db.cursor(dictionary=True)

    cursor.execute("""
        SELECT
        COUNT(*) AS total_products,
        SUM(quantity) AS total_stock,
        SUM(quantity * price) AS inventory_value,
        SUM(CASE WHEN quantity <= 5 THEN 1 ELSE 0 END) AS low_stock
        FROM products
    """)

    result = cursor.fetchone()

    cursor.close()
    db.close()

    return jsonify(result)


# 2. VIEW PRODUCTS
@app.route('/products', methods=['GET'])
def view_products():

    db = connect_db()
    cursor = db.cursor(dictionary=True)

    cursor.execute("SELECT * FROM products")

    products = cursor.fetchall()

    cursor.close()
    db.close()

    return jsonify(products)


# 3. ADD PRODUCT
@app.route('/products', methods=['POST'])
def add_product():

    data = request.get_json(silent=True) or {}

    try:
        name = data['product_name'].strip()
        category = data.get('category', '')
        quantity = int(data['quantity'])
        price = float(data['price'])

        if not name or quantity < 0 or price < 0:
            raise ValueError()

    except (KeyError, TypeError, ValueError):
        return jsonify({"error": "Invalid product details"}), 400

    db = connect_db()
    cursor = db.cursor()

    cursor.execute("""
        INSERT INTO products
        (product_name, category, quantity, price)
        VALUES (%s, %s, %s, %s)
    """, (name, category, quantity, price))

    db.commit()

    cursor.close()
    db.close()

    return jsonify({
        "message": "Product added successfully"
    }), 201


# 4. UPDATE PRODUCT
@app.route('/products/<int:id>', methods=['PUT'])
def update_product(id):

    data = request.get_json(silent=True) or {}

    try:
        name = data['product_name'].strip()
        category = data.get('category', '')
        quantity = int(data['quantity'])
        price = float(data['price'])

        if not name or quantity < 0 or price < 0:
            raise ValueError()

    except (KeyError, TypeError, ValueError):
        return jsonify({"error": "Invalid product details"}), 400

    db = connect_db()
    cursor = db.cursor()

    cursor.execute("""
        UPDATE products
        SET product_name=%s,
            category=%s,
            quantity=%s,
            price=%s
        WHERE id=%s
    """, (name, category, quantity, price, id))

    db.commit()
    updated = cursor.rowcount

    cursor.close()
    db.close()

    if not updated:
        return jsonify({"error": "Product not found"}), 404

    return jsonify({"message": "Product updated successfully"})


# 5. DELETE PRODUCT
@app.route('/products/<int:id>', methods=['DELETE'])
def delete_product(id):

    db = connect_db()
    cursor = db.cursor()

    cursor.execute("SELECT id FROM products WHERE id=%s", (id,))

    if not cursor.fetchone():
        cursor.close()
        db.close()
        return jsonify({"error": "Product not found"}), 404

    cursor.execute("DELETE FROM products WHERE id=%s", (id,))

    db.commit()

    cursor.close()
    db.close()

    return jsonify({"message": "Product deleted successfully"})


# 6. STOCK IN / STOCK OUT
@app.route('/stock', methods=['POST'])
def manage_stock():

    data = request.get_json(silent=True) or {}

    try:
        product_id = int(data['product_id'])
        quantity = int(data['quantity'])
        action = data['action']

        if quantity <= 0 or action not in ['IN', 'OUT']:
            raise ValueError()

    except (KeyError, TypeError, ValueError):
        return jsonify({"error": "Invalid stock details"}), 400

    db = connect_db()
    cursor = db.cursor()

    try:
        db.start_transaction()

        cursor.execute(
            "SELECT quantity FROM products WHERE id=%s FOR UPDATE",
            (product_id,)
        )

        product = cursor.fetchone()

        if not product:
            db.rollback()
            return jsonify({"error": "Product not found"}), 404

        current = product[0]

        if action == 'OUT' and current < quantity:
            db.rollback()
            return jsonify({"error": "Insufficient stock"}), 400

        new_quantity = (
            current + quantity if action == 'IN'
            else current - quantity
        )

        cursor.execute(
            "UPDATE products SET quantity=%s WHERE id=%s",
            (new_quantity, product_id)
        )

        cursor.execute("""
            INSERT INTO stock_transactions
            (product_id, transaction_type, quantity)
            VALUES (%s, %s, %s)
        """, (product_id, action, quantity))

        db.commit()

        return jsonify({
            "message": "Stock updated successfully",
            "new_quantity": new_quantity
        })

    except mysql.connector.Error:
        db.rollback()
        return jsonify({"error": "Database error"}), 500

    finally:
        cursor.close()
        db.close()


# 7. RECORD SALES
@app.route('/sales', methods=['POST'])
def record_sales():

    data = request.get_json(silent=True) or {}

    try:
        product_id = int(data['product_id'])
        quantity = int(data['quantity'])

        if quantity <= 0:
            raise ValueError()

    except (KeyError, TypeError, ValueError):
        return jsonify({"error": "Invalid sales details"}), 400

    db = connect_db()
    cursor = db.cursor()

    try:
        db.start_transaction()

        cursor.execute("""
            SELECT quantity, price
            FROM products
            WHERE id=%s
            FOR UPDATE
        """, (product_id,))

        product = cursor.fetchone()

        if not product:
            db.rollback()
            return jsonify({"error": "Product not found"}), 404

        stock, price = product

        if stock < quantity:
            db.rollback()
            return jsonify({"error": "Insufficient stock"}), 400

        total = price * quantity

        cursor.execute("""
            UPDATE products
            SET quantity=quantity-%s
            WHERE id=%s
        """, (quantity, product_id))

        cursor.execute("""
            INSERT INTO sales
            (product_id, quantity, total_amount)
            VALUES (%s, %s, %s)
        """, (product_id, quantity, total))

        cursor.execute("""
            INSERT INTO stock_transactions
            (product_id, transaction_type, quantity)
            VALUES (%s, 'OUT', %s)
        """, (product_id, quantity))

        db.commit()

        return jsonify({
            "message": "Sale recorded successfully",
            "total_amount": float(total)
        }), 201

    except mysql.connector.Error:
        db.rollback()
        return jsonify({"error": "Database error"}), 500

    finally:
        cursor.close()
        db.close()


# 8. VIEW SUPPLIERS
@app.route('/suppliers', methods=['GET'])
def view_suppliers():

    db = connect_db()
    cursor = db.cursor(dictionary=True)

    cursor.execute("SELECT * FROM suppliers")

    result = cursor.fetchall()

    cursor.close()
    db.close()

    return jsonify(result)


# 9. ADD SUPPLIER
@app.route('/suppliers', methods=['POST'])
def add_supplier():

    data = request.get_json(silent=True) or {}
    name = data.get('supplier_name', '').strip()

    if not name:
        return jsonify({"error": "Supplier name is required"}), 400

    db = connect_db()
    cursor = db.cursor()

    cursor.execute("""
        INSERT INTO suppliers
        (supplier_name, contact, email)
        VALUES (%s, %s, %s)
    """, (
        name,
        data.get('contact', ''),
        data.get('email', '')
    ))

    db.commit()

    cursor.close()
    db.close()

    return jsonify({
        "message": "Supplier added successfully"
    }), 201


# RUN APPLICATION
if __name__ == '__main__':
    app.run(debug=True)
