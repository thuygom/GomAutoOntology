-- Synthetic data only. Amounts are KRW; discounts are per line, not per unit.
CREATE TABLE customers (
    customer_id integer PRIMARY KEY,
    customer_name text NOT NULL,
    region text NOT NULL
);
CREATE TABLE products (
    product_id integer PRIMARY KEY,
    product_name text NOT NULL,
    category text NOT NULL
);
CREATE TABLE orders (
    order_id integer PRIMARY KEY,
    customer_id integer NOT NULL REFERENCES customers(customer_id),
    ordered_on date NOT NULL,
    status text NOT NULL CHECK (status IN ('PAID', 'PENDING', 'CANCELLED'))
);
CREATE TABLE order_items (
    item_id integer PRIMARY KEY,
    order_id integer NOT NULL REFERENCES orders(order_id),
    product_id integer NOT NULL REFERENCES products(product_id),
    quantity integer NOT NULL CHECK (quantity > 0),
    unit_price numeric(12,2) NOT NULL CHECK (unit_price >= 0),
    discount_amount numeric(12,2) NOT NULL DEFAULT 0
        CHECK (discount_amount >= 0 AND discount_amount <= quantity * unit_price)
);
COMMENT ON TABLE customers IS '고객 한 행. 주문이 없는 고객도 포함한다. Customer grain.';
COMMENT ON TABLE products IS '제품 한 행. Product grain.';
COMMENT ON TABLE orders IS '주문 한 행. 매출은 PAID 주문만 포함하고 ordered_on으로 기간을 정한다.';
COMMENT ON TABLE order_items IS '주문 품목 한 행. 순금액(KRW)=quantity*unit_price-discount_amount. 할인액은 행 전체 금액.';
COMMENT ON COLUMN orders.status IS 'PAID=결제완료, PENDING=결제대기, CANCELLED=취소. 매출은 PAID만 포함.';
COMMENT ON COLUMN orders.ordered_on IS '주문일. 월별 매출의 시간 기준.';
COMMENT ON COLUMN order_items.discount_amount IS 'KRW 단위 품목 행 전체 할인액. 수량을 다시 곱하지 않는다.';
COMMENT ON COLUMN order_items.unit_price IS 'KRW 단위 개당 가격.';
