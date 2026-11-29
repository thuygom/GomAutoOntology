# 합성 판매 데이터의 의미 계약

작성 주체는 이 작업을 수행한 Codex 익스텐션이다. NVIDIA 모델이 생성한 산출물이 아니다. 근거는 실제 PostgreSQL의 컬럼·PK·FK·주석과 [합성 데이터](../fixtures/data.sql)다. 표본 값만으로 관계를 추정하지 않았다.

| 개념 | 식별자·행 단위 | 모집단·관계 |
| --- | --- | --- |
| Customer | `customers.customer_id`, 고객 1명/행 | 주문이 없는 고객 포함. 주문과 1:N |
| Order | `orders.order_id`, 주문 1건/행 | 고객 N:1, 품목 1:N. `customer_id`는 NOT NULL FK |
| OrderItem | `order_items.item_id`, 주문 품목 1건/행 | 주문·제품 각각 N:1, 두 FK 모두 NOT NULL |
| Product | `products.product_id`, 제품 1개/행 | 품목과 1:N |

모든 FK 대상은 PK다. 관찰된 원천에는 고객 4명, 제품 3개, 주문 6건, 품목 9건이 있다. `orders.customer_id = customers.customer_id`, `order_items.order_id = orders.order_id`, `order_items.product_id = products.product_id`만 조인 관계로 사용한다.

`LineNetKRW = quantity * unit_price - discount_amount`는 **품목 행 단위 KRW 금액**이다. `unit_price`만 개당 가격이며 `discount_amount`는 행 전체 할인액이다. 품목 9번은 수량 2 × 5,000원 − 2,000원 = 8,000원이다. 할인액에 수량을 곱하면 6,000원으로 잘못 계산된다.

매출은 `status='PAID'`인 주문의 `LineNetKRW` 합이다. `PENDING`, `CANCELLED`는 제외하고 `ordered_on`을 시간 기준으로 사용한다. 2026년 1월은 `[2026-01-01, 2026-02-01)`이다. 원천에는 결제일·환불·세금·통화 환산 정보가 없으므로 이를 추정하지 않는다. 빈 집계는 `COALESCE(...,0)`로 처리한다.

주문 수는 주문 단위다. 품목을 조인한 뒤에는 `COUNT(DISTINCT order_id)`를 사용한다. 결제 완료 주문은 4건이고 그 주문의 품목은 7개이므로 `COUNT(*)`는 주문 수가 아니다. 주문 없는 고객까지 포함하려면 고객을 기준으로 LEFT JOIN하고 `PAID` 조건을 ON에 둔다.

광고 ROI·이익·환불률 질문은 필요한 원천이 없어 현재 정의로 답할 수 없다. 이 판단은 Codex가 스키마를 검토한 결과이며, NVIDIA 자동 질의의 거부 동작을 테스트했다는 뜻은 아니다.

모델 파일에는 `Term`, `ColumnAttribute`, `Semantic FK`, 품목 단위 SQL Attribute를 저장한다. PK·FK·권한은 PostgreSQL에서 별도로 집행한다. Term 설명과 인증 표시는 실행 권한이나 운영 승인을 대체하지 않는다.
