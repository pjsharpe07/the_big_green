with goals_added AS (
	SELECT 
		  team_id AS asa_team_id
		, CAST(season_name AS INT) AS season
		, minutes
		, unnest(data) AS data
	FROM {{ source('asa', 'team_goals_added') }}
	WHERE competition = '{{ var("competition") }}'
) 
	  SELECT 
	  asa_team_id
	, season
	, minutes
	, data.action_type
	, data.num_actions_for
	, data.goals_added_for
	, data.num_actions_against
	, data.goals_added_against
FROM goals_added