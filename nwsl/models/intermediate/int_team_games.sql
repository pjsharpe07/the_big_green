with team_games AS (
    SELECT 
        asa_game_id
        , season
        , matchday
        , date_time_utc
        , status
        , asa_home_team_id AS asa_team_id
        , asa_away_team_id AS asa_opp_team_id
        , true AS is_home
        , home_score AS goals_for
        , away_score AS goals_against
        , expanded_minutes
        , knockout_game
        , extra_time
        , penalties
        , home_penalties AS penalties_for
        , away_penalties AS penalties_against
    FROM {{ ref('stg_asa_games') }}
    UNION ALL
    SELECT 
        asa_game_id
        , season
        , matchday
        , date_time_utc
        , status
        , asa_away_team_id AS asa_team_id
        , asa_home_team_id AS asa_opp_team_id
        , false AS is_home
        , away_score AS goals_for 
        , home_score AS goals_against
        , expanded_minutes
        , knockout_game
        , extra_time
        , penalties
        , away_penalties AS penalties_for 
        , home_penalties AS penalties_against
    FROM {{ ref('stg_asa_games') }}
)
SELECT *,
    CASE WHEN status <> 'FullTime'        THEN NULL
         WHEN goals_for > goals_against   THEN 'W'
         WHEN goals_for = goals_against   THEN 'D'
         ELSE 'L' END AS result,
    CASE WHEN status <> 'FullTime'        THEN NULL
         WHEN goals_for > goals_against   THEN 3
         WHEN goals_for = goals_against   THEN 1
         ELSE 0 END AS points
FROM team_games