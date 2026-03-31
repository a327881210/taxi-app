"""
滴滴打车 - 云端服务器入口
支持 Railway / Render / 任意 Linux 云服务器
"""
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from flask_socketio import SocketIO, emit, join_room, leave_room
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
import os, uuid, random, sys

# ========== 路径处理 ==========
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FRONTEND_DIR = os.path.join(BASE_DIR, 'frontend')

# ========== 应用初始化 ==========
app = Flask(__name__, static_folder=FRONTEND_DIR)

# 从环境变量读取配置（云端部署时设置，本地测试有默认值）
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'taxi-cloud-secret-2024')

# 数据库：优先用 PostgreSQL（Railway 免费提供），其次用 SQLite
DATABASE_URL = os.environ.get('DATABASE_URL', f'sqlite:///{os.path.join(BASE_DIR, "taxi.db")}')
# Railway 的 PostgreSQL URL 以 postgres:// 开头，需改为 postgresql://
if DATABASE_URL.startswith('postgres://'):
    DATABASE_URL = DATABASE_URL.replace('postgres://', 'postgresql://', 1)
app.config['SQLALCHEMY_DATABASE_URI'] = DATABASE_URL
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

CORS(app, origins="*")
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='eventlet')
db = SQLAlchemy(app)

# ========== 数据模型 ==========
import enum

class UserType(enum.Enum):
    PASSENGER = 'passenger'
    DRIVER = 'driver'

class User(db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    phone = db.Column(db.String(20), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    user_type = db.Column(db.String(20), nullable=False, default='passenger')
    nickname = db.Column(db.String(50))
    avatar = db.Column(db.String(255))
    real_name = db.Column(db.String(50))
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    passenger_profile = db.relationship('PassengerProfile', backref='user', uselist=False)
    driver_profile = db.relationship('DriverProfile', backref='user', uselist=False)

    def to_dict(self):
        return {'id': self.id, 'phone': self.phone, 'nickname': self.nickname,
                'avatar': self.avatar, 'user_type': self.user_type,
                'is_active': self.is_active, 'created_at': self.created_at.isoformat()}

class PassengerProfile(db.Model):
    __tablename__ = 'passenger_profiles'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), unique=True)
    emergency_contact = db.Column(db.String(20))
    emergency_name = db.Column(db.String(50))
    total_rides = db.Column(db.Integer, default=0)
    total_spent = db.Column(db.Numeric(10, 2), default=0)
    rating = db.Column(db.Numeric(3, 2), default=5.0)

class DriverProfile(db.Model):
    __tablename__ = 'driver_profiles'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), unique=True)
    license_number = db.Column(db.String(50))
    driving_years = db.Column(db.Integer, default=0)
    total_rides = db.Column(db.Integer, default=0)
    total_earnings = db.Column(db.Numeric(10, 2), default=0)
    rating = db.Column(db.Numeric(3, 2), default=5.0)
    is_online = db.Column(db.Boolean, default=False)
    is_verified = db.Column(db.Boolean, default=False)
    current_lat = db.Column(db.Numeric(10, 7))
    current_lng = db.Column(db.Numeric(10, 7))
    location_updated_at = db.Column(db.DateTime)
    vehicle = db.relationship('Vehicle', backref='driver', uselist=False)

class Vehicle(db.Model):
    __tablename__ = 'vehicles'
    id = db.Column(db.Integer, primary_key=True)
    driver_id = db.Column(db.Integer, db.ForeignKey('driver_profiles.id'), unique=True)
    plate_number = db.Column(db.String(20), nullable=False)
    brand = db.Column(db.String(50))
    model = db.Column(db.String(50))
    color = db.Column(db.String(20))
    vehicle_type = db.Column(db.String(20), default='economy')
    seat_count = db.Column(db.Integer, default=4)
    year = db.Column(db.Integer)

    def to_dict(self):
        return {'id': self.id, 'plate_number': self.plate_number, 'brand': self.brand,
                'model': self.model, 'color': self.color, 'vehicle_type': self.vehicle_type,
                'seat_count': self.seat_count, 'year': self.year}

class Order(db.Model):
    __tablename__ = 'orders'
    id = db.Column(db.Integer, primary_key=True)
    order_no = db.Column(db.String(30), unique=True)
    passenger_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    driver_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    pickup_address = db.Column(db.String(255))
    pickup_lat = db.Column(db.Numeric(10, 7))
    pickup_lng = db.Column(db.Numeric(10, 7))
    dropoff_address = db.Column(db.String(255))
    dropoff_lat = db.Column(db.Numeric(10, 7))
    dropoff_lng = db.Column(db.Numeric(10, 7))
    vehicle_type = db.Column(db.String(20), default='economy')
    status = db.Column(db.String(30), default='pending')
    estimated_price = db.Column(db.Numeric(8, 2))
    actual_price = db.Column(db.Numeric(8, 2))
    estimated_distance = db.Column(db.Numeric(8, 2))
    estimated_duration = db.Column(db.Integer)
    remark = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    accepted_at = db.Column(db.DateTime)
    arrived_at = db.Column(db.DateTime)
    started_at = db.Column(db.DateTime)
    completed_at = db.Column(db.DateTime)
    cancelled_at = db.Column(db.DateTime)
    cancelled_by = db.Column(db.String(20))
    cancel_reason = db.Column(db.Text)

    def to_dict(self):
        return {
            'id': self.id, 'order_no': self.order_no,
            'passenger_id': self.passenger_id, 'driver_id': self.driver_id,
            'pickup_address': self.pickup_address, 'pickup_lat': float(self.pickup_lat) if self.pickup_lat else None,
            'pickup_lng': float(self.pickup_lng) if self.pickup_lng else None,
            'dropoff_address': self.dropoff_address, 'dropoff_lat': float(self.dropoff_lat) if self.dropoff_lat else None,
            'dropoff_lng': float(self.dropoff_lng) if self.dropoff_lng else None,
            'vehicle_type': self.vehicle_type, 'status': self.status,
            'estimated_price': float(self.estimated_price) if self.estimated_price else None,
            'actual_price': float(self.actual_price) if self.actual_price else None,
            'estimated_distance': float(self.estimated_distance) if self.estimated_distance else None,
            'estimated_duration': self.estimated_duration,
            'remark': self.remark,
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }

class Payment(db.Model):
    __tablename__ = 'payments'
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'))
    payment_no = db.Column(db.String(30), unique=True)
    amount = db.Column(db.Numeric(8, 2))
    status = db.Column(db.String(20), default='pending')
    payment_method = db.Column(db.String(20))
    transaction_id = db.Column(db.String(50))
    paid_at = db.Column(db.DateTime)

class LocationLog(db.Model):
    __tablename__ = 'location_logs'
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'))
    lat = db.Column(db.Numeric(10, 7))
    lng = db.Column(db.Numeric(10, 7))
    speed = db.Column(db.Numeric(6, 2))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

with app.app_context():
    db.create_all()

# ========== 工具函数 ==========
import jwt, hashlib, math
from functools import wraps

def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

def verify_password(stored_hash, password):
    return stored_hash == hashlib.sha256(password.encode()).hexdigest()

def generate_token(user_id, user_type):
    import time
    payload = {'user_id': user_id, 'user_type': user_type, 'exp': int(time.time()) + 7*24*3600}
    return jwt.encode(payload, app.config['SECRET_KEY'], algorithm='HS256')

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = request.headers.get('Authorization', '').replace('Bearer ', '')
        if not token:
            return jsonify({'error': '未登录'}), 401
        try:
            payload = jwt.decode(token, app.config['SECRET_KEY'], algorithms=['HS256'])
            request.current_user_id = payload['user_id']
            request.current_user_type = payload['user_type']
        except Exception:
            return jsonify({'error': 'Token无效或已过期'}), 401
        return f(*args, **kwargs)
    return decorated

def driver_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = request.headers.get('Authorization', '').replace('Bearer ', '')
        if not token:
            return jsonify({'error': '未登录'}), 401
        try:
            payload = jwt.decode(token, app.config['SECRET_KEY'], algorithms=['HS256'])
            if payload['user_type'] not in ['driver', 'UserType.DRIVER']:
                return jsonify({'error': '需要司机权限'}), 403
            request.current_user_id = payload['user_id']
            request.current_user_type = payload['user_type']
        except Exception:
            return jsonify({'error': 'Token无效或已过期'}), 401
        return f(*args, **kwargs)
    return decorated

def passenger_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = request.headers.get('Authorization', '').replace('Bearer ', '')
        if not token:
            return jsonify({'error': '未登录'}), 401
        try:
            payload = jwt.decode(token, app.config['SECRET_KEY'], algorithms=['HS256'])
            if payload['user_type'] not in ['passenger', 'UserType.PASSENGER']:
                return jsonify({'error': '需要乘客权限'}), 403
            request.current_user_id = payload['user_id']
            request.current_user_type = payload['user_type']
        except Exception:
            return jsonify({'error': 'Token无效或已过期'}), 401
        return f(*args, **kwargs)
    return decorated

def calculate_distance(lat1, lng1, lat2, lng2):
    R = 6371
    lat1, lng1, lat2, lng2 = map(lambda x: float(x) * math.pi / 180, [lat1, lng1, lat2, lng2])
    dlat = lat2 - lat1; dlng = lng2 - lng1
    a = math.sin(dlat/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin(dlng/2)**2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))

def generate_order_no():
    return f"TX{datetime.now().strftime('%Y%m%d%H%M%S')}{random.randint(1000,9999)}"

def generate_payment_no():
    return f"PAY{datetime.now().strftime('%Y%m%d%H%M%S')}{random.randint(1000,9999)}"

# ========== 前端静态文件 ==========
@app.route('/')
def index():
    return send_from_directory(FRONTEND_DIR, 'index.html')

@app.route('/driver')
def driver_page():
    return send_from_directory(FRONTEND_DIR, 'driver.html')

@app.route('/<path:filename>')
def static_files(filename):
    return send_from_directory(FRONTEND_DIR, filename)

# ========== 健康检查 ==========
@app.route('/health')
def health():
    return jsonify({'status': 'ok', 'time': datetime.utcnow().isoformat()})

# ========== 认证 API ==========
@app.route('/api/auth/register', methods=['POST'])
def register():
    data = request.json
    phone = data.get('phone'); password = data.get('password')
    user_type = data.get('user_type', 'passenger')
    if not phone or not password:
        return jsonify({'error': '手机号和密码不能为空'}), 400
    if len(phone) != 11 or not phone.isdigit():
        return jsonify({'error': '手机号格式不正确'}), 400
    if len(password) < 6:
        return jsonify({'error': '密码至少6位'}), 400
    if User.query.filter_by(phone=phone).first():
        return jsonify({'error': '手机号已注册'}), 400
    new_user = User(phone=phone, password_hash=hash_password(password),
                    user_type=user_type, nickname=f"用户{phone[-4:]}")
    db.session.add(new_user); db.session.flush()
    if user_type == 'passenger':
        db.session.add(PassengerProfile(user_id=new_user.id))
    else:
        db.session.add(DriverProfile(user_id=new_user.id))
    db.session.commit()
    token = generate_token(new_user.id, user_type)
    return jsonify({'message': '注册成功', 'token': token, 'user': new_user.to_dict()}), 201

@app.route('/api/auth/login', methods=['POST'])
def login():
    data = request.json
    phone = data.get('phone'); password = data.get('password')
    if not phone or not password:
        return jsonify({'error': '手机号和密码不能为空'}), 400
    user = User.query.filter_by(phone=phone).first()
    if not user or not verify_password(user.password_hash, password):
        return jsonify({'error': '手机号或密码错误'}), 401
    if not user.is_active:
        return jsonify({'error': '账号已被禁用'}), 403
    token = generate_token(user.id, user.user_type)
    return jsonify({'message': '登录成功', 'token': token, 'user': user.to_dict()})

@app.route('/api/auth/profile', methods=['GET'])
@login_required
def get_profile():
    user = User.query.get(request.current_user_id)
    if not user: return jsonify({'error': '用户不存在'}), 404
    result = user.to_dict()
    if user.user_type in ['passenger'] and user.passenger_profile:
        result['profile'] = {'total_rides': user.passenger_profile.total_rides,
                             'total_spent': float(user.passenger_profile.total_spent),
                             'rating': float(user.passenger_profile.rating)}
    elif user.user_type in ['driver'] and user.driver_profile:
        result['profile'] = {'total_rides': user.driver_profile.total_rides,
                             'total_earnings': float(user.driver_profile.total_earnings),
                             'rating': float(user.driver_profile.rating),
                             'is_online': user.driver_profile.is_online,
                             'is_verified': user.driver_profile.is_verified}
        if user.driver_profile.vehicle:
            result['vehicle'] = user.driver_profile.vehicle.to_dict()
    return jsonify(result)

@app.route('/api/auth/profile', methods=['PUT'])
@login_required
def update_profile():
    user = User.query.get(request.current_user_id)
    if not user: return jsonify({'error': '用户不存在'}), 404
    data = request.json
    if 'nickname' in data: user.nickname = data['nickname']
    if 'avatar' in data: user.avatar = data['avatar']
    db.session.commit()
    return jsonify({'message': '更新成功', 'user': user.to_dict()})

# ========== 司机 API ==========
@app.route('/api/driver/vehicle', methods=['POST'])
@driver_required
def add_vehicle():
    user = User.query.get(request.current_user_id)
    if not user.driver_profile: return jsonify({'error': '司机资料不存在'}), 404
    data = request.json
    if user.driver_profile.vehicle: return jsonify({'error': '已有车辆信息'}), 400
    vehicle = Vehicle(driver_id=user.driver_profile.id,
                      plate_number=data['plate_number'], brand=data.get('brand'),
                      model=data.get('model'), color=data.get('color'),
                      vehicle_type=data.get('vehicle_type', 'economy'),
                      seat_count=data.get('seat_count', 4), year=data.get('year'))
    db.session.add(vehicle); db.session.commit()
    return jsonify({'message': '车辆添加成功', 'vehicle': vehicle.to_dict()}), 201

@app.route('/api/driver/online', methods=['POST'])
@driver_required
def go_online():
    user = User.query.get(request.current_user_id)
    if not user.driver_profile: return jsonify({'error': '司机资料不存在'}), 404
    data = request.json
    lat, lng = data.get('lat'), data.get('lng')
    if lat is None or lng is None: return jsonify({'error': '请提供当前位置'}), 400
    user.driver_profile.is_online = True
    user.driver_profile.current_lat = lat
    user.driver_profile.current_lng = lng
    user.driver_profile.location_updated_at = datetime.utcnow()
    db.session.commit()
    return jsonify({'message': '上线成功', 'is_online': True})

@app.route('/api/driver/offline', methods=['POST'])
@driver_required
def go_offline():
    user = User.query.get(request.current_user_id)
    if not user.driver_profile: return jsonify({'error': '司机资料不存在'}), 404
    user.driver_profile.is_online = False
    db.session.commit()
    return jsonify({'message': '下线成功', 'is_online': False})

@app.route('/api/driver/location', methods=['PUT'])
@driver_required
def update_location():
    user = User.query.get(request.current_user_id)
    if not user.driver_profile: return jsonify({'error': '司机资料不存在'}), 404
    data = request.json
    user.driver_profile.current_lat = data.get('lat')
    user.driver_profile.current_lng = data.get('lng')
    user.driver_profile.location_updated_at = datetime.utcnow()
    db.session.commit()
    return jsonify({'message': '位置更新成功'})

# ========== 定价 API ==========
@app.route('/api/pricing/estimate', methods=['POST'])
def estimate_price():
    data = request.json
    try:
        dist = calculate_distance(data['pickup_lat'], data['pickup_lng'],
                                   data['dropoff_lat'], data['dropoff_lng'])
        km = float(dist)
        prices = {
            'economy':  round(max(10, 8  + km * 1.8), 1),
            'comfort':  round(max(15, 12 + km * 2.5), 1),
            'business': round(max(25, 20 + km * 4.0), 1),
        }
        vehicle_type = data.get('vehicle_type', 'economy')
        return jsonify({'distance_km': km, 'duration_minutes': int(km / 0.5),
                        'price': {'total_price': prices.get(vehicle_type, prices['economy']),
                                  'all_prices': prices}})
    except Exception as e:
        return jsonify({'error': str(e)}), 400

# ========== 订单 API ==========
@app.route('/api/orders', methods=['POST'])
@passenger_required
def create_order():
    user = User.query.get(request.current_user_id)
    data = request.json
    dist = calculate_distance(data['pickup_lat'], data['pickup_lng'],
                               data['dropoff_lat'], data['dropoff_lng'])
    km = float(dist)
    prices = {'economy': max(10, 8+km*1.8), 'comfort': max(15, 12+km*2.5), 'business': max(25, 20+km*4)}
    vt = data.get('vehicle_type', 'economy')
    price = round(prices.get(vt, prices['economy']), 2)
    order = Order(order_no=generate_order_no(), passenger_id=user.id,
                  pickup_address=data['pickup_address'], pickup_lat=data['pickup_lat'],
                  pickup_lng=data['pickup_lng'], dropoff_address=data['dropoff_address'],
                  dropoff_lat=data['dropoff_lat'], dropoff_lng=data['dropoff_lng'],
                  vehicle_type=vt, status='pending', estimated_price=price,
                  estimated_distance=dist, estimated_duration=int(km/0.5),
                  remark=data.get('remark', ''))
    db.session.add(order); db.session.flush()
    db.session.add(Payment(order_id=order.id, payment_no=generate_payment_no(), amount=price))
    db.session.commit()
    socketio.emit('new_order', {'order': order.to_dict()}, namespace='/dispatch')
    return jsonify({'message': '叫车成功，正在为您寻找司机', 'order': order.to_dict()}), 201

@app.route('/api/orders', methods=['GET'])
@login_required
def get_orders():
    uid = request.current_user_id; utype = request.current_user_type
    if utype == 'passenger':
        orders = Order.query.filter_by(passenger_id=uid).order_by(Order.created_at.desc()).all()
    else:
        orders = Order.query.filter_by(driver_id=uid).order_by(Order.created_at.desc()).all()
    return jsonify({'orders': [o.to_dict() for o in orders]})

@app.route('/api/orders/<int:order_id>', methods=['GET'])
@login_required
def get_order_detail(order_id):
    order = Order.query.get(order_id)
    if not order: return jsonify({'error': '订单不存在'}), 404
    uid = request.current_user_id
    if order.passenger_id != uid and order.driver_id != uid:
        return jsonify({'error': '无权查看此订单'}), 403
    return jsonify(order.to_dict())

@app.route('/api/orders/<int:order_id>/accept', methods=['POST'])
@driver_required
def accept_order(order_id):
    user = User.query.get(request.current_user_id)
    order = Order.query.get(order_id)
    if not order: return jsonify({'error': '订单不存在'}), 404
    if order.status != 'pending': return jsonify({'error': '订单已被接单'}), 400
    order.driver_id = user.id; order.status = 'accepted'; order.accepted_at = datetime.utcnow()
    db.session.commit()
    socketio.emit('order_accepted', {'order': order.to_dict(), 'driver': {
        'id': user.id, 'nickname': user.nickname, 'phone': user.phone,
        'rating': float(user.driver_profile.rating) if user.driver_profile else 5.0,
        'vehicle': user.driver_profile.vehicle.to_dict() if user.driver_profile and user.driver_profile.vehicle else None
    }}, room=f'passenger_{order.passenger_id}', namespace='/dispatch')
    return jsonify({'message': '接单成功', 'order': order.to_dict()})

@app.route('/api/orders/<int:order_id>/arrive', methods=['POST'])
@driver_required
def arrive_pickup(order_id):
    user = User.query.get(request.current_user_id)
    order = Order.query.get(order_id)
    if not order or order.driver_id != user.id: return jsonify({'error': '订单不存在或无权操作'}), 404
    order.status = 'arrived'; order.arrived_at = datetime.utcnow(); db.session.commit()
    socketio.emit('driver_arrived', {'order': order.to_dict()},
                  room=f'passenger_{order.passenger_id}', namespace='/dispatch')
    return jsonify({'message': '已通知乘客', 'order': order.to_dict()})

@app.route('/api/orders/<int:order_id>/start', methods=['POST'])
@driver_required
def start_ride(order_id):
    user = User.query.get(request.current_user_id)
    order = Order.query.get(order_id)
    if not order or order.driver_id != user.id: return jsonify({'error': '订单不存在或无权操作'}), 404
    order.status = 'in_progress'; order.started_at = datetime.utcnow(); db.session.commit()
    socketio.emit('ride_started', {'order': order.to_dict()},
                  room=f'passenger_{order.passenger_id}', namespace='/dispatch')
    return jsonify({'message': '行程开始', 'order': order.to_dict()})

@app.route('/api/orders/<int:order_id>/complete', methods=['POST'])
@driver_required
def complete_ride(order_id):
    user = User.query.get(request.current_user_id)
    order = Order.query.get(order_id)
    if not order or order.driver_id != user.id: return jsonify({'error': '订单不存在或无权操作'}), 404
    order.status = 'completed'; order.completed_at = datetime.utcnow()
    order.actual_price = order.estimated_price
    if user.driver_profile:
        user.driver_profile.total_rides += 1
        user.driver_profile.total_earnings += order.actual_price
    passenger = User.query.get(order.passenger_id)
    if passenger and passenger.passenger_profile:
        passenger.passenger_profile.total_rides += 1
        passenger.passenger_profile.total_spent += order.actual_price
    db.session.commit()
    socketio.emit('ride_completed', {'order': order.to_dict()},
                  room=f'passenger_{order.passenger_id}', namespace='/dispatch')
    return jsonify({'message': '行程完成', 'order': order.to_dict()})

@app.route('/api/orders/<int:order_id>/cancel', methods=['POST'])
@login_required
def cancel_order(order_id):
    order = Order.query.get(order_id)
    if not order: return jsonify({'error': '订单不存在'}), 404
    uid = request.current_user_id
    if order.passenger_id != uid and order.driver_id != uid:
        return jsonify({'error': '无权操作此订单'}), 403
    if order.status in ['completed', 'cancelled']: return jsonify({'error': '订单已结束'}), 400
    data = request.json or {}
    order.status = 'cancelled'; order.cancelled_at = datetime.utcnow()
    order.cancelled_by = request.current_user_type
    order.cancel_reason = data.get('reason', '')
    db.session.commit()
    return jsonify({'message': '订单已取消', 'order': order.to_dict()})

@app.route('/api/orders/<int:order_id>/pay', methods=['POST'])
@passenger_required
def pay_order(order_id):
    order = Order.query.get(order_id)
    if not order: return jsonify({'error': '订单不存在'}), 404
    if order.status != 'completed': return jsonify({'error': '订单未完成'}), 400
    payment = Payment.query.filter_by(order_id=order_id).first()
    if not payment: return jsonify({'error': '支付记录不存在'}), 404
    if payment.status == 'paid': return jsonify({'error': '订单已支付'}), 400
    data = request.json or {}
    payment.status = 'paid'; payment.payment_method = data.get('payment_method', 'wechat')
    payment.paid_at = datetime.utcnow()
    payment.transaction_id = f"SIM{datetime.now().strftime('%Y%m%d%H%M%S')}{random.randint(1000,9999)}"
    db.session.commit()
    return jsonify({'message': '支付成功'})

@app.route('/api/nearby-drivers', methods=['GET'])
def get_nearby_drivers():
    lat = request.args.get('lat', type=float)
    lng = request.args.get('lng', type=float)
    radius = request.args.get('radius', default=5, type=float)
    if lat is None or lng is None: return jsonify({'error': '请提供位置信息'}), 400
    drivers = DriverProfile.query.filter_by(is_online=True).all()
    result = []
    for d in drivers:
        if d.current_lat and d.current_lng:
            dist = calculate_distance(lat, lng, float(d.current_lat), float(d.current_lng))
            if dist <= radius:
                user = User.query.get(d.user_id)
                if user:
                    result.append({'driver_id': user.id, 'nickname': user.nickname,
                                   'rating': float(d.rating), 'lat': float(d.current_lat),
                                   'lng': float(d.current_lng), 'distance_km': float(dist),
                                   'vehicle': d.vehicle.to_dict() if d.vehicle else None})
    result.sort(key=lambda x: x['distance_km'])
    return jsonify({'drivers': result})

@app.route('/api/vehicle-types', methods=['GET'])
def get_vehicle_types():
    return jsonify({'vehicle_types': [
        {'type': 'economy', 'name': '经济型', 'base_price': 8, 'per_km': 1.8},
        {'type': 'comfort', 'name': '舒适型', 'base_price': 12, 'per_km': 2.5},
        {'type': 'business', 'name': '商务型', 'base_price': 20, 'per_km': 4.0},
    ]})

# ========== WebSocket ==========
@socketio.on('connect', namespace='/dispatch')
def handle_connect():
    print(f'客户端已连接')

@socketio.on('disconnect', namespace='/dispatch')
def handle_disconnect():
    print('客户端已断开')

@socketio.on('join_passenger_room', namespace='/dispatch')
def handle_join_passenger(data):
    pid = data.get('passenger_id')
    if pid:
        room = f'passenger_{pid}'
        join_room(room)
        emit('joined', {'room': room})

@socketio.on('join_driver_room', namespace='/dispatch')
def handle_join_driver(data):
    did = data.get('driver_id')
    if did:
        room = f'driver_{did}'
        join_room(room)
        emit('joined', {'room': room})

@socketio.on('update_driver_location', namespace='/dispatch')
def handle_driver_location(data):
    driver_id = data.get('driver_id')
    order_id = data.get('order_id')
    lat = data.get('lat'); lng = data.get('lng')
    if driver_id and order_id and lat and lng:
        try:
            db.session.add(LocationLog(order_id=order_id, lat=lat, lng=lng, speed=data.get('speed')))
            db.session.commit()
        except Exception:
            db.session.rollback()
        order = Order.query.get(order_id)
        if order:
            emit('driver_location_update', {'order_id': order_id, 'lat': lat, 'lng': lng},
                 room=f'passenger_{order.passenger_id}')

# ========== 启动 ==========
if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    print(f"服务启动在端口 {port}")
    socketio.run(app, host='0.0.0.0', port=port, debug=False)
