SELECT
    xgoals.asa_player_id
    , xgoals.asa_team_id
    , xgoals.season
    -- asa's position for this season; can differ from dim_players
    , xgoals.general_position AS season_position
    , COUNT(*) OVER (PARTITION BY xgoals.asa_player_id, xgoals.season) AS num_teams_in_season
    , xpass.count_games AS games_played
    , xgoals.minutes_played
    --- goals / xgoals
    -- points_added and xpoints_added are left out for now
    , xgoals.goals
    , xgoals.shots
    , xgoals.shots_on_target
    , xgoals.xgoals AS shot_xg
    , xgoals.goals_minus_xgoals AS goals_minus_shot_xg
    , xgoals.xplace AS shot_xg_placement_added
    --- assists
    , xgoals.key_passes
    , xgoals.primary_assists
    , xgoals.xassists
    , xgoals.primary_assists_minus_xassists
    , xgoals.goals_plus_primary_assists
    , xgoals.xgoals_plus_xassists AS shot_xg_plus_xassists
    --- xpass
    , xpass.attempted_passes
    , xpass.pass_completion_percentage
    , xpass.xpass_completion_percentage
    , xpass.passes_completed_over_expected
    , xpass.passes_completed_over_expected_p100
    , xpass.avg_distance_yds AS avg_pass_distance_yds
    , xpass.avg_vertical_distance_yds AS avg_pass_vertical_distance_yds
    , xpass.share_team_touches
    --- gplus
    -- asa classifies some goal keepers as field players so they have null fields here. 
    -- see int_gk_team_season for their gplus calculations
    , (
        gplus.dribbling_goals_added_raw
        + gplus.fouling_goals_added_raw
        + gplus.interrupting_goals_added_raw
        + gplus.passing_goals_added_raw
        + gplus.receiving_goals_added_raw
        + gplus.shooting_goals_added_raw
    ) AS total_goals_added
    , (
        gplus.dribbling_goals_added_above_avg
        + gplus.fouling_goals_added_above_avg
        + gplus.interrupting_goals_added_above_avg
        + gplus.passing_goals_added_above_avg
        + gplus.receiving_goals_added_above_avg
        + gplus.shooting_goals_added_above_avg
    ) AS total_goals_added_above_avg
    , gplus.dribbling_num_actions
    , gplus.dribbling_goals_added_raw AS dribbling_goals_added
    , gplus.dribbling_goals_added_above_avg
    , gplus.fouling_num_actions
    , gplus.fouling_goals_added_raw AS fouling_goals_added
    , gplus.fouling_goals_added_above_avg
    , gplus.interrupting_num_actions
    , gplus.interrupting_goals_added_raw AS interrupting_goals_added
    , gplus.interrupting_goals_added_above_avg
    , gplus.passing_num_actions
    , gplus.passing_goals_added_raw AS passing_goals_added
    , gplus.passing_goals_added_above_avg
    , gplus.receiving_num_actions
    , gplus.receiving_goals_added_raw AS receiving_goals_added
    , gplus.receiving_goals_added_above_avg
    , gplus.shooting_num_actions
    , gplus.shooting_goals_added_raw AS shooting_goals_added
    , gplus.shooting_goals_added_above_avg
FROM {{ ref('stg_asa_player_xgoals') }} AS xgoals
LEFT JOIN {{ ref('stg_asa_player_xpass') }} AS xpass
    ON
        xgoals.asa_player_id = xpass.asa_player_id
        AND xgoals.asa_team_id = xpass.asa_team_id
        AND xgoals.season = xpass.season
LEFT JOIN {{ ref('int_player_gplus_season') }} AS gplus
    ON
        xgoals.asa_player_id = gplus.asa_player_id
        AND xgoals.asa_team_id = gplus.asa_team_id
        AND xgoals.season = gplus.season
