PIVOT {{ ref('stg_asa_player_gplus') }}
ON action_type IN (
    'dribbling', 'fouling', 'interrupting', 'passing', 'receiving', 'shooting'
)
USING
SUM(count_actions) AS count_actions
, SUM(goals_added_raw) AS goals_added_raw
, SUM(goals_added_above_avg) AS goals_added_above_avg
GROUP BY asa_player_id, asa_team_id, season, general_position, asa_gplus_minutes
