SELECT
    TRY_CAST(season_name AS INT) AS season
    , game_id AS asa_game_id
    , matchday
    , status
    , CAST(date_time_utc AS TIMESTAMPTZ) AS date_time_utc
    , home_team_id AS asa_home_team_id
    , away_team_id AS asa_away_team_id
    , stadium_id AS asa_stadium_id
    , attendance
    , home_manager_id AS asa_home_manager_id
    , away_manager_id AS asa_away_manager_id
    , referee_id AS asa_referee_id
    , home_score
    , away_score
    , COALESCE(extra_time, FALSE) AS extra_time
    , COALESCE(knockout_game, FALSE) AS knockout_game
    , COALESCE(penalties, FALSE) AS penalties
    , home_penalties
    , away_penalties
    , expanded_minutes
FROM {{ source('asa', 'games') }}
WHERE competition = '{{ var("competition") }}'
