SELECT
	player_id AS asa_player_id
	, team_id AS asa_team_id
	, CAST(season_name AS INT) AS season
	--- leave this out as it is not always correct
--	, general_position
	, count_games
	, minutes_played
	, share_team_touches
	, attempted_passes
	, avg_distance_yds
	, avg_vertical_distance_yds
	, pass_completion_percentage
	, passes_completed_over_expected
	, passes_completed_over_expected_p100
	, xpass_completion_percentage
FROM {{ source('asa', 'player_xpass') }} 
WHERE competition = '{{ var("competition") }}'