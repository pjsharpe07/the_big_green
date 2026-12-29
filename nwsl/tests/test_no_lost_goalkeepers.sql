-- fct_gk_team_season keeps only rows where asa lists the player as GK that season.
-- Fails if that filter drops a real keeper: someone with goalkeeper g+, or whose
-- main position in dim_players is GK.
SELECT
    xgoals.asa_player_id
    , xgoals.asa_team_id
    , xgoals.season
    , xgoals.minutes_played
FROM {{ ref('stg_asa_gk_xgoals') }} AS xgoals
LEFT JOIN {{ ref('int_gk_gplus_season') }} AS gplus
    ON
        xgoals.asa_player_id = gplus.asa_player_id
        AND xgoals.asa_team_id = gplus.asa_team_id
        AND xgoals.season = gplus.season
LEFT JOIN {{ ref('dim_players') }} AS player
    ON xgoals.asa_player_id = player.asa_player_id
LEFT JOIN {{ ref('fct_gk_team_season') }} AS mart
    ON
        xgoals.asa_player_id = mart.asa_player_id
        AND xgoals.asa_team_id = mart.asa_team_id
        AND xgoals.season = mart.season
WHERE
    mart.asa_player_id IS NULL
    AND (gplus.asa_player_id IS NOT NULL OR player.primary_general_position = 'GK')
