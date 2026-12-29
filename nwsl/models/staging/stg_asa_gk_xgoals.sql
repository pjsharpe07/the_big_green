SELECT
    player_id AS asa_player_id
    , CAST(season_name AS INT) AS season
    , team_id AS asa_team_id
    , minutes_played
    , saves
    , goals_conceded
    , shots_faced
    , share_headed_shots
    , xgoals_gk_faced
    , goals_divided_by_xgoals_gk
    , goals_minus_xgoals_gk
FROM {{ source('asa', 'goalkeeper_xgoals') }}
WHERE competition = '{{ var("competition") }}'
