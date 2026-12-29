SELECT
    seasons.asa_player_id
    , player.player_name
    , seasons.asa_team_id
    , team.team_name AS asa_team_name
    , seasons.season
    , seasons.season_position
    , seasons.num_teams_in_season

    --- playing time
    , seasons.games_played
    , seasons.minutes_played

    --- goals / xg
    , seasons.goals
    , seasons.shots
    , seasons.shots_on_target
    , seasons.shot_xg
    , seasons.goals_minus_shot_xg
    , seasons.shot_xg_placement_added

    --- assists
    , seasons.key_passes
    , seasons.primary_assists
    , seasons.xassists
    , seasons.primary_assists_minus_xassists
    , seasons.goals_plus_primary_assists
    , seasons.shot_xg_plus_xassists

    --- passing
    , seasons.attempted_passes
    , seasons.pass_completion_percentage
    , seasons.xpass_completion_percentage
    , seasons.passes_completed_over_expected
    , seasons.passes_completed_over_expected_p100
    , seasons.avg_pass_distance_yds
    , seasons.avg_pass_vertical_distance_yds
    , seasons.share_team_touches

    --- goals added (g+): totals, then by action type
    , seasons.total_goals_added
    , seasons.total_goals_added_above_avg
    , seasons.dribbling_num_actions
    , seasons.dribbling_goals_added
    , seasons.dribbling_goals_added_above_avg
    , seasons.fouling_num_actions
    , seasons.fouling_goals_added
    , seasons.fouling_goals_added_above_avg
    , seasons.interrupting_num_actions
    , seasons.interrupting_goals_added
    , seasons.interrupting_goals_added_above_avg
    , seasons.passing_num_actions
    , seasons.passing_goals_added
    , seasons.passing_goals_added_above_avg
    , seasons.receiving_num_actions
    , seasons.receiving_goals_added
    , seasons.receiving_goals_added_above_avg
    , seasons.shooting_num_actions
    , seasons.shooting_goals_added
    , seasons.shooting_goals_added_above_avg
FROM {{ ref('int_player_team_season') }} AS seasons
LEFT JOIN {{ ref('dim_players') }} AS player
    ON seasons.asa_player_id = player.asa_player_id
LEFT JOIN {{ ref('dim_teams') }} AS team
    ON seasons.asa_team_id = team.asa_team_id
