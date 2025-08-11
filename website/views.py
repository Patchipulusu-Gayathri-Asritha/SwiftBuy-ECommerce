from flask import Blueprint, render_template, flash, redirect, request, jsonify, url_for
from .models import Product, Cart, Order
from flask_login import login_required, current_user
from . import db
from intasend import APIService


views = Blueprint('views', __name__)

API_PUBLISHABLE_KEY = 'YOUR_PUBLISHABLE_KEY'

API_TOKEN = 'YOUR_API_TOKEN'


@views.route('/')
def home():

    items = Product.query.filter_by(flash_sale=True)

    return render_template('home.html', items=items, cart=Cart.query.filter_by(customer_link=current_user.id).all()
                           if current_user.is_authenticated else [])


@views.route('/add-to-cart/<int:item_id>')
@login_required
def add_to_cart(item_id):
    item_to_add = Product.query.get(item_id)
    item_exists = Cart.query.filter_by(product_link=item_id, customer_link=current_user.id).first()
    if item_exists:
        try:
            item_exists.quantity = item_exists.quantity + 1
            db.session.commit()
            flash(f' Quantity of { item_exists.product.product_name } has been updated')
            return redirect(request.referrer)
        except Exception as e:
            print('Quantity not Updated', e)
            flash(f'Quantity of { item_exists.product.product_name } not updated')
            return redirect(request.referrer)

    new_cart_item = Cart()
    new_cart_item.quantity = 1
    new_cart_item.product_link = item_to_add.id
    new_cart_item.customer_link = current_user.id

    try:
        db.session.add(new_cart_item)
        db.session.commit()
        flash(f'{new_cart_item.product.product_name} added to cart')
    except Exception as e:
        print('Item not added to cart', e)
        flash(f'{new_cart_item.product.product_name} has not been added to cart')

    return redirect(request.referrer)


@views.route('/cart')
@login_required
def show_cart():
    cart = Cart.query.filter_by(customer_link=current_user.id).all()
    amount = 0
    for item in cart:
        amount += item.product.current_price * item.quantity

    return render_template('cart.html', cart=cart, amount=amount, total=amount+200)


@views.route('/pluscart')
@login_required
def plus_cart():
    if request.method == 'GET':
        cart_id = request.args.get('cart_id')
        cart_item = Cart.query.get(cart_id)

        # Get product stock
        stock_quantity = cart_item.product.in_stock

        # Increase only if less than stock
        if cart_item.quantity < stock_quantity:
            cart_item.quantity += 1
            db.session.commit()

        cart = Cart.query.filter_by(customer_link=current_user.id).all()
        amount = sum(item.product.current_price * item.quantity for item in cart)

        data = {
            'quantity': cart_item.quantity,
            'amount': amount,
            'total': amount + 200
        }

        return jsonify(data)


@views.route('/minuscart')
@login_required
def minus_cart():
    if request.method == 'GET':
        cart_id = request.args.get('cart_id')
        cart_item = Cart.query.get(cart_id)

        # Decrease only if greater than 1
        if cart_item.quantity > 1:
            cart_item.quantity -= 1
            db.session.commit()

        cart = Cart.query.filter_by(customer_link=current_user.id).all()
        amount = sum(item.product.current_price * item.quantity for item in cart)

        data = {
            'quantity': cart_item.quantity,
            'amount': amount,
            'total': amount + 200
        }

        return jsonify(data)


@views.route('removecart')
@login_required
def remove_cart():
    if request.method == 'GET':
        cart_id = request.args.get('cart_id')
        cart_item = Cart.query.get(cart_id)
        db.session.delete(cart_item)
        db.session.commit()

        cart = Cart.query.filter_by(customer_link=current_user.id).all()

        amount = 0

        for item in cart:
            amount += item.product.current_price * item.quantity

        data = {
            'quantity': cart_item.quantity,
            'amount': amount,
            'total': amount + 200
        }

        return jsonify(data)


@views.route('/place-order')
@login_required
def place_order():
    customer_cart = Cart.query.filter_by(customer_link=current_user.id).all()

    if not customer_cart:
        flash('Your cart is empty')
        return redirect('/')

    try:
        for item in customer_cart:
            # Create a new order
            new_order = Order(
                quantity=item.quantity,
                price=item.product.current_price,
                status='Placed',  # You can change this as needed
                product_link=item.product_link,
                customer_link=item.customer_link
            )
            db.session.add(new_order)

            # Update product stock
            product = Product.query.get(item.product_link)
            if product.in_stock >= item.quantity:
                product.in_stock -= item.quantity
            else:
                flash(f"Not enough stock for {product.product_name}")
                return redirect('/cart')

            # Remove item from cart
            db.session.delete(item)

        db.session.commit()
        flash('Order placed successfully')
        return render_template("order_success.html")

    except Exception as e:
        db.session.rollback()
        print("Order placement error:", e)
        flash('Order not placed')
        return redirect('/')

@views.route('/withdraw-order/<int:order_id>', methods=['POST'])
@login_required
def withdraw_order(order_id):
    order = Order.query.get_or_404(order_id)

    if order.customer_link != current_user.id:
        flash("You are not authorized to cancel this order.")
        return redirect(url_for('views.order'))

    if order.status in ['Delivered', 'Canceled']:
        flash("This order cannot be canceled.")
        return redirect(url_for('views.order'))

    try:
        # Restore stock
        product = Product.query.get(order.product_link)
        product.in_stock += order.quantity

        # Update order status
        order.status = 'Canceled'
        db.session.commit()

        flash("Order has been canceled and stock restored.")
    except Exception as e:
        db.session.rollback()
        flash("Error canceling order.")
        print("Cancel error:", e)

    return redirect(url_for('views.order'))


@views.route('/orders')
@login_required
def order():
    orders = Order.query.filter_by(customer_link=current_user.id).all()
    return render_template('orders.html', orders=orders)


@views.route('/search', methods=['GET', 'POST'])
def search():
    if request.method == 'POST':
        search_query = request.form.get('search')
        items = Product.query.filter(Product.product_name.ilike(f'%{search_query}%')).all()
        return render_template('search.html', items=items, cart=Cart.query.filter_by(customer_link=current_user.id).all()
                           if current_user.is_authenticated else [])

    return render_template('search.html')



@views.route('/show-item/<int:item_id>')
def show_item(item_id):
    item = Product.query.get(item_id)
    print("Product is : ", item.product_picture)
    return render_template('display_item.html', item=item)










