"""
SQL query builders for the Streamlit dashboard.

All queries use a `filtered_orders` CTE as the entry point so that date,
state, and category filters are applied consistently and payment values
are never double-counted across queries.

Every filter value is bound as a SQL parameter via SQLAlchemy (never
interpolated into the query string), so this holds up even if a state or
category name ever contains a character like an apostrophe.
"""

from sqlalchemy import text


def _filtered_orders_cte(start, end, states, categories):
    """
    Returns (cte_sql, params) — a WITH clause that produces a de-duplicated
    set of order rows matching the selected date range, customer states,
    and product categories, along with the bind parameter values it needs.
    """
    state_join = (
        "JOIN customers c ON o.customer_id = c.customer_id"
        if states else ""
    )
    cat_joins = (
        "JOIN order_items oi ON o.order_id = oi.order_id\n"
        "        JOIN products pr ON oi.product_id = pr.product_id"
        if categories else ""
    )

    conditions = ["o.order_purchase_timestamp BETWEEN :start AND :end"]
    params = {"start": start, "end": end}

    if states:
        state_keys = [f"state_{i}" for i in range(len(states))]
        conditions.append(
            f"c.customer_state IN ({', '.join(':' + k for k in state_keys)})"
        )
        params.update(zip(state_keys, states))

    if categories:
        cat_keys = [f"category_{i}" for i in range(len(categories))]
        conditions.append(
            f"pr.product_category_name IN ({', '.join(':' + k for k in cat_keys)})"
        )
        params.update(zip(cat_keys, categories))

    where = "\n          AND ".join(conditions)

    cte_sql = f"""
    WITH filtered_orders AS (
        SELECT DISTINCT
            o.order_id,
            o.customer_id,
            o.order_status,
            o.order_purchase_timestamp
        FROM orders o
        {state_join}
        {cat_joins}
        WHERE {where}
    )"""
    return cte_sql, params


def kpis_query(start, end, states, categories):
    cte, params = _filtered_orders_cte(start, end, states, categories)
    sql = f"""
    {cte},
    order_totals AS (
        SELECT order_id, SUM(payment_value) AS order_total
        FROM payments
        GROUP BY order_id
    )
    SELECT
        SUM(ot.order_total)                      AS total_revenue,
        COUNT(DISTINCT fo.order_id)              AS total_orders,
        AVG(ot.order_total)                      AS avg_order_value,
        ROUND(AVG(r.review_score)::numeric, 2)   AS avg_review_score
    FROM filtered_orders fo
    JOIN order_totals ot ON fo.order_id = ot.order_id
    LEFT JOIN reviews r  ON fo.order_id = r.order_id
    """
    return text(sql).bindparams(**params)


def monthly_revenue_query(start, end, states, categories):
    cte, params = _filtered_orders_cte(start, end, states, categories)
    sql = f"""
    {cte},
    monthly AS (
        SELECT
            date_trunc('month', fo.order_purchase_timestamp)::date AS month,
            SUM(p.payment_value)               AS total_revenue,
            COUNT(DISTINCT fo.order_id)        AS total_orders
        FROM filtered_orders fo
        JOIN payments p ON fo.order_id = p.order_id
        WHERE fo.order_status != 'canceled'
        GROUP BY 1
    )
    SELECT
        month,
        total_revenue,
        total_orders,
        ROUND(
            (total_revenue - LAG(total_revenue) OVER (ORDER BY month))
            / NULLIF(LAG(total_revenue) OVER (ORDER BY month), 0) * 100,
            2
        ) AS mom_growth_pct
    FROM monthly
    ORDER BY month
    """
    return text(sql).bindparams(**params)


def order_status_query(start, end, states, categories):
    cte, params = _filtered_orders_cte(start, end, states, categories)
    sql = f"""
    {cte}
    SELECT
        fo.order_status,
        COUNT(*) AS order_count
    FROM filtered_orders fo
    GROUP BY 1
    ORDER BY 2 DESC
    """
    return text(sql).bindparams(**params)


def revenue_by_category_query(start, end, states, categories):
    cte, params = _filtered_orders_cte(start, end, states, categories)
    sql = f"""
    {cte}
    SELECT
        COALESCE(pr.product_category_name, 'Unknown') AS category,
        SUM(oi.price)                                  AS total_revenue,
        COUNT(DISTINCT fo.order_id)                    AS total_orders
    FROM filtered_orders fo
    JOIN order_items oi ON fo.order_id   = oi.order_id
    JOIN products pr    ON oi.product_id = pr.product_id
    GROUP BY 1
    ORDER BY total_revenue DESC
    LIMIT 15
    """
    return text(sql).bindparams(**params)


def revenue_by_state_query(start, end, states, categories):
    cte, params = _filtered_orders_cte(start, end, states, categories)
    sql = f"""
    {cte},
    order_totals AS (
        SELECT order_id, SUM(payment_value) AS order_total
        FROM payments
        GROUP BY order_id
    )
    SELECT
        c.customer_state            AS state,
        SUM(ot.order_total)         AS total_revenue,
        COUNT(DISTINCT fo.order_id) AS total_orders
    FROM filtered_orders fo
    JOIN customers c     ON fo.customer_id = c.customer_id
    JOIN order_totals ot ON fo.order_id    = ot.order_id
    GROUP BY 1
    ORDER BY total_revenue DESC
    LIMIT 20
    """
    return text(sql).bindparams(**params)


def top_sellers_query(start, end, states, categories):
    cte, params = _filtered_orders_cte(start, end, states, categories)
    sql = f"""
    {cte}
    SELECT
        s.seller_id,
        s.seller_city,
        s.seller_state,
        SUM(oi.price + oi.shipping_charges)    AS total_revenue,
        COUNT(DISTINCT fo.order_id)             AS orders_fulfilled,
        ROUND(AVG(r.review_score)::numeric, 2) AS avg_review_score
    FROM filtered_orders fo
    JOIN order_items oi ON fo.order_id  = oi.order_id
    JOIN sellers s      ON oi.seller_id = s.seller_id
    LEFT JOIN reviews r ON fo.order_id  = r.order_id
    GROUP BY 1, 2, 3
    ORDER BY total_revenue DESC
    LIMIT 10
    """
    return text(sql).bindparams(**params)


def payment_type_query(start, end, states, categories):
    cte, params = _filtered_orders_cte(start, end, states, categories)
    sql = f"""
    {cte}
    SELECT
        p.payment_type,
        COUNT(DISTINCT fo.order_id) AS total_orders,
        SUM(p.payment_value)        AS total_revenue
    FROM filtered_orders fo
    JOIN payments p ON fo.order_id = p.order_id
    GROUP BY 1
    ORDER BY total_revenue DESC
    """
    return text(sql).bindparams(**params)


def cohort_retention_query(start, end, states, categories):
    """
    Monthly cohort retention within the selected filters: for each cohort
    (customers grouped by the month of their first order in the filtered
    window), what share are still ordering in each subsequent month.
    Capped at 12 months out to keep the heatmap readable.
    """
    cte, params = _filtered_orders_cte(start, end, states, categories)
    sql = f"""
    {cte},
    customer_first_order AS (
        SELECT
            customer_id,
            date_trunc('month', MIN(order_purchase_timestamp))::date AS cohort_month
        FROM filtered_orders
        GROUP BY customer_id
    ),
    customer_orders AS (
        SELECT
            fo.customer_id,
            cfo.cohort_month,
            (
                EXTRACT(YEAR FROM AGE(
                    date_trunc('month', fo.order_purchase_timestamp),
                    cfo.cohort_month
                )) * 12
                + EXTRACT(MONTH FROM AGE(
                    date_trunc('month', fo.order_purchase_timestamp),
                    cfo.cohort_month
                ))
            )::int AS months_since_first
        FROM filtered_orders fo
        JOIN customer_first_order cfo ON fo.customer_id = cfo.customer_id
    ),
    cohort_sizes AS (
        SELECT cohort_month, COUNT(DISTINCT customer_id) AS cohort_size
        FROM customer_first_order
        GROUP BY cohort_month
    ),
    retention AS (
        SELECT
            co.cohort_month,
            co.months_since_first,
            COUNT(DISTINCT co.customer_id) AS active_customers
        FROM customer_orders co
        GROUP BY co.cohort_month, co.months_since_first
    )
    SELECT
        r.cohort_month,
        cs.cohort_size,
        r.months_since_first,
        r.active_customers,
        ROUND(r.active_customers::numeric / cs.cohort_size * 100, 2) AS retention_pct
    FROM retention r
    JOIN cohort_sizes cs ON r.cohort_month = cs.cohort_month
    WHERE r.months_since_first BETWEEN 0 AND 12
    ORDER BY r.cohort_month, r.months_since_first
    """
    return text(sql).bindparams(**params)
