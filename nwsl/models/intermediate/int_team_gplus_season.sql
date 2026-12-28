PIVOT {{ ref('stg_asa_team_gplus') }}
ON action_type IN (
    'claiming', 'dribbling', 'fouling', 'interrupting', 'passing', 'receiving', 'shooting'
)
USING
SUM(num_actions_for) AS num_actions_for
, SUM(goals_added_for) AS goals_added_for
, SUM(num_actions_against) AS num_actions_against
, SUM(goals_added_against) AS goals_added_against
GROUP BY asa_team_id, season, asa_gplus_minutes
