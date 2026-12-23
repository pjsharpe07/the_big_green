SELECT
    game_id AS asa_game_id
    , home_team_id AS asa_home_team_id
    , away_team_id AS asa_away_team_id
    , home_xpoints
    , away_xpoints
    , home_player_xgoals AS home_player_xg
    , away_player_xgoals AS away_player_xg
    , home_team_xgoals AS home_team_xg
    , away_team_xgoals AS away_team_xg
FROM {{ source('asa', 'game_xgoals') }}
WHERE competition = '{{ var("competition") }}'
