SELECT d.month AS service_month,pl.plan,s.label AS specialty,
 count(*) AS paid_lines,sum(f.cents) AS paid_cents
FROM fact_claim_line f JOIN dim_member m USING(member)
 JOIN dim_enrollment e USING(member,start)
 JOIN dim_plan pl ON e.plan=pl.plan
 JOIN dim_provider p ON f.provider=p.id
 JOIN dim_service s ON s.label=p.specialty
 JOIN dim_date d ON d.service=f.service
WHERE f.cents>0 GROUP BY 1,2,3 ORDER BY 1,2,3;
