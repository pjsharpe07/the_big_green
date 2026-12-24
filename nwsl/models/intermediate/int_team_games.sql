WITH team_games AS (
    SELECT
        games.asa_game_id
        , games.season
        , games.matchday
        , games.date_time_utc
        , games.status
        , games.asa_home_team_id AS asa_team_id
        , games.asa_away_team_id AS asa_opp_team_id
        , TRUE AS is_home
        , games.home_score AS goals_for
        , games.away_score AS goals_against
        , xgoals.home_xpoints AS xpoints_for
        , xgoals.away_xpoints AS xpoints_against
        , xgoals.home_player_xg AS player_xg_for
        , xgoals.away_player_xg AS player_xg_against
        , xgoals.home_team_xg AS team_xg_for
        , xgoals.away_team_xg AS team_xg_against
        , games.expanded_minutes
        , games.knockout_game
        , games.extra_time
        , games.penalties
        , games.home_penalties AS penalties_for
        , games.away_penalties AS penalties_against
    FROM {{ ref('stg_asa_games') }} AS games
    LEFT JOIN {{ ref('stg_asa_game_xgoals') }} AS xgoals
        ON
            games.asa_game_id = xgoals.asa_game_id
            AND games.asa_home_team_id = xgoals.asa_home_team_id
    UNION ALL
    SELECT
        games.asa_game_id
        , games.season
        , games.matchday
        , games.date_time_utc
        , games.status
        , games.asa_away_team_id AS asa_team_id
        , games.asa_home_team_id AS asa_opp_team_id
        , FALSE AS is_home
        , games.away_score AS goals_for
        , games.home_score AS goals_against
        , xgoals.away_xpoints AS xpoints_for
        , xgoals.home_xpoints AS xpoints_against
        , xgoals.away_player_xg AS player_xg_for
        , xgoals.home_player_xg AS player_xg_against
        , xgoals.away_team_xg AS team_xg_for
        , xgoals.home_team_xg AS team_xg_against
        , games.expanded_minutes
        , games.knockout_game
        , games.extra_time
        , games.penalties
        , games.away_penalties AS penalties_for
        , games.home_penalties AS penalties_against
    FROM {{ ref('stg_asa_games') }} AS games
    LEFT JOIN {{ ref('stg_asa_game_xgoals') }} AS xgoals
        ON
            games.asa_game_id = xgoals.asa_game_id
            AND games.asa_away_team_id = xgoals.asa_away_team_id
)

SELECT
    *
    , CASE
        WHEN status <> 'FullTime' THEN NULL
        WHEN penalties AND penalties_for > penalties_against THEN 'W'
        WHEN penalties AND penalties_for < penalties_against THEN 'L'
        WHEN goals_for > goals_against THEN 'W'
        WHEN goals_for = goals_against THEN 'D'
        ELSE 'L'
    END AS result
    , CASE
        WHEN status <> 'FullTime' OR knockout_game THEN NULL
        WHEN goals_for > goals_against THEN 3
        WHEN goals_for = goals_against THEN 1
        ELSE 0
    END AS points
FROM team_games
