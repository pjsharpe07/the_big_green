PIVOT {{ ref('stg_asa_team_gplus') }}
ON action_type IN ('Claiming', 'Dribbling', 'Fouling', 'Interrupting', 'Passing', 'Receiving', 'Shooting')
USING
	sum(num_actions_for) AS num_actions_for
	, sum(goals_added_for) AS goals_added_for
	, sum(num_actions_against) AS num_actions_against
	, sum(goals_added_against) AS goals_added_against
GROUP BY asa_team_id, season, minutes
