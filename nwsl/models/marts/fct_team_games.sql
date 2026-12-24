SELECT
    games.asa_game_id
    , games.season
    , games.matchday
    , games.date_time_utc
    , games.status
    , games.asa_team_id
    , team.team_name AS asa_team_name
    , games.asa_opp_team_id
    , opp_team.team_name AS asa_opp_team_name
    , games.is_home

    --- goals/xg stats
    , games.goals_for
    , games.goals_against
    , games.xpoints_for
    , games.xpoints_against
    , games.player_xg_for
    , games.player_xg_against
    , games.team_xg_for
    , games.team_xg_against

    --- context
    , games.expanded_minutes
    , games.knockout_game
    , games.extra_time
    , games.penalties
    , games.penalties_for
    , games.penalties_against
    , games.result
    , games.points
FROM {{ ref('int_team_games') }} AS games
LEFT JOIN {{ ref('stg_asa_teams') }} AS team
    ON games.asa_team_id = team.asa_team_id
LEFT JOIN {{ ref('stg_asa_teams') }} AS opp_team
    ON games.asa_opp_team_id = opp_team.asa_team_id
