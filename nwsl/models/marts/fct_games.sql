-- one row per game. Game attributes come from staging; result/points come from
-- int_team_games so the points rules live in one place.
SELECT
    g.asa_game_id
    , g.season
    , g.matchday
    , g.date_time_utc
    , g.status
    , g.knockout_game

    -- teams
    , g.asa_home_team_id
    , home_team.team_name AS home_team_name
    , home_team.team_abbreviation AS home_team_abbreviation
    , g.asa_away_team_id
    , away_team.team_name AS away_team_name
    , away_team.team_abbreviation AS away_team_abbreviation

    -- score
    , g.home_score
    , g.away_score
    , g.extra_time
    , g.penalties
    , g.home_penalties
    , g.away_penalties

    -- xgoals
    , home.xpoints_for AS home_xpoints
    , away.xpoints_for AS away_xpoints
    , home.player_xg_for AS home_player_xg
    , away.player_xg_for AS away_player_xg
    , home.team_xg_for AS home_team_xg
    , away.team_xg_for AS away_team_xg

    -- result / points (from int_team_games)
    , home.result AS home_result
    , away.result AS away_result
    , home.points AS home_points
    , away.points AS away_points

    -- context
    , g.asa_stadium_id
    , g.attendance
    , g.asa_home_manager_id
    , g.asa_away_manager_id
    , g.asa_referee_id
    , g.expanded_minutes

FROM {{ ref('stg_asa_games') }} AS g
INNER JOIN {{ ref('int_team_games') }} AS home
    ON
        g.asa_game_id = home.asa_game_id
        AND home.is_home
INNER JOIN {{ ref('int_team_games') }} AS away
    ON
        g.asa_game_id = away.asa_game_id
        AND NOT away.is_home
LEFT JOIN {{ ref('dim_teams') }} AS home_team
    ON g.asa_home_team_id = home_team.asa_team_id
LEFT JOIN {{ ref('dim_teams') }} AS away_team
    ON g.asa_away_team_id = away_team.asa_team_id
