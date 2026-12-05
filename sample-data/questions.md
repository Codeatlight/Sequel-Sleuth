# Sample questions

Upload `customers.csv`, `products.csv` and `orders.csv` together, or `shop.xlsx` on its own, then ask these.
The correct answers below were worked out with the SQL shown, so you can check the agent against them.
Everything in this data is made up.

**How many orders were delivered?**

Answer: 206

```sql
SELECT COUNT(*) FROM orders WHERE status = 'delivered'
```

**Which city has the most customers?**

Answer: Bengaluru, 10

```sql
SELECT city, COUNT(*) AS customers FROM customers GROUP BY city ORDER BY customers DESC LIMIT 1
```

**What is the best-selling product by quantity, counting delivered orders only?**

Answer: Masala chai, 250 g, 28

```sql
SELECT p.product_name, SUM(o.quantity) AS units FROM orders o JOIN products p USING (product_id) WHERE o.status = 'delivered' GROUP BY p.product_id ORDER BY units DESC LIMIT 1
```

**What is the total revenue from delivered orders, in rupees?**

Answer: 200281

```sql
SELECT SUM(o.quantity * p.price_inr) FROM orders o JOIN products p USING (product_id) WHERE o.status = 'delivered'
```

**Which product category earned the most from delivered orders?**

Answer: Gifts, 64974

```sql
SELECT p.category, SUM(o.quantity * p.price_inr) AS revenue FROM orders o JOIN products p USING (product_id) WHERE o.status = 'delivered' GROUP BY p.category ORDER BY revenue DESC LIMIT 1
```

**Which customer spent the most on delivered orders?**

Answer: Arjun Reddy, 12841

```sql
SELECT c.name, SUM(o.quantity * p.price_inr) AS spent FROM orders o JOIN products p USING (product_id) JOIN customers c USING (customer_id) WHERE o.status = 'delivered' GROUP BY c.customer_id ORDER BY spent DESC LIMIT 1
```

**How many orders were returned in each month of 2025?**

Answer: 2025-01, 4; 2025-02, 1; 2025-03, 1; 2025-04, 2; 2025-05, 2; 2025-07, 6; 2025-09, 1; 2025-10, 1

```sql
SELECT substr(order_date, 1, 7) AS month, COUNT(*) FROM orders WHERE status = 'returned' GROUP BY month ORDER BY month
```

**Which customers have never placed an order?**

Answer: Ravi Iyer

```sql
SELECT name FROM customers WHERE customer_id NOT IN (SELECT customer_id FROM orders) ORDER BY name
```
