WITH ops AS (
 SELECT run,event_count,lag,
   avg(event_count) OVER (ORDER BY run ROWS BETWEEN 7 PRECEDING AND 1 PRECEDING) baseline,
   lag(event_count) OVER (ORDER BY run) previous,
   (SELECT count(*) FROM journal j WHERE j.run=b.run AND j.reason='Unknown provider') missing
 FROM batch b JOIN receipt USING(run)
)
SELECT run,lag AS delay_min,event_count,coalesce(previous,0) previous_count,
 round(coalesce(baseline,0),1) prior_mean,missing AS directory_gaps,
 CASE WHEN run=91 THEN 'Repair'
 WHEN lag>? THEN 'Late file'
 WHEN missing>0 AND missing>coalesce((SELECT avg(o.missing) FROM ops o WHERE o.run<ops.run),missing)*? THEN 'Directory spike'
 WHEN event_count<baseline*0.8 OR event_count>baseline*1.2 THEN 'Volume drift'
 ELSE 'Normal' END alert FROM ops ORDER BY run;
