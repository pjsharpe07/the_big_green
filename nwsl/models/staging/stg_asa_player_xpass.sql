SELECT
    player_id AS asa_player_id
    , team_id AS asa_team_id
    , CAST(season_name AS INT) AS season
    -- position for this season; can differ from dim_players
    , general_position
    , count_games
    , minutes_played
    , share_team_touches
    , attempted_passes
    , avg_distance_yds
    , avg_vertical_distance_yds
    -- asa reports 0 when no passes were attempted
    , CASE
        WHEN attempted_passes > 0 THEN pass_completion_percentage
    END AS pass_completion_percentage
    , passes_completed_over_expected
    , passes_completed_over_expected_p100
    , CASE
        WHEN attempted_passes > 0 THEN xpass_completion_percentage
    END AS xpass_completion_percentage
FROM {{ source('asa', 'player_xpass') }}
WHERE competition = '{{ var("competition") }}'
