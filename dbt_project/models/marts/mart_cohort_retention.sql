-- Monthly cohort retention: customers grouped by the month of their first
-- order, tracked against the share of that cohort still ordering in each
-- subsequent month. Capped at 12 months out to keep the mart bounded.

with customer_first_order as (
    select
        customer_id,
        date_trunc('month', min(order_purchase_timestamp))::date as cohort_month
    from {{ ref('stg_orders') }}
    group by customer_id
),

customer_orders as (
    select
        o.customer_id,
        cfo.cohort_month,
        (
            extract(year from age(
                date_trunc('month', o.order_purchase_timestamp),
                cfo.cohort_month
            )) * 12
            + extract(month from age(
                date_trunc('month', o.order_purchase_timestamp),
                cfo.cohort_month
            ))
        )::int as months_since_first
    from {{ ref('stg_orders') }} as o
    inner join customer_first_order as cfo on o.customer_id = cfo.customer_id
),

cohort_sizes as (
    select
        cohort_month,
        count(distinct customer_id) as cohort_size
    from customer_first_order
    group by cohort_month
),

retention as (
    select
        co.cohort_month,
        co.months_since_first,
        count(distinct co.customer_id) as active_customers
    from customer_orders co
    where co.months_since_first between 0 and 12
    group by co.cohort_month, co.months_since_first
)

select
    r.cohort_month,
    cs.cohort_size,
    r.months_since_first,
    r.active_customers,
    round(r.active_customers::numeric / cs.cohort_size * 100, 2) as retention_pct
from retention r
inner join cohort_sizes cs on r.cohort_month = cs.cohort_month
order by r.cohort_month, r.months_since_first
