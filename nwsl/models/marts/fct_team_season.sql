SELECT
    seasons.asa_team_id
    , team.team_name AS asa_team_name
    , seasons.season

    --- record / points
    , seasons.games_played
    , seasons.non_knockout_games_played
    , seasons.wins
    , seasons.draws
    , seasons.losses
    , seasons.points
    , seasons.xpoints_for
    , seasons.xpoints_against

    --- goals/xg stats
    , seasons.goals_for
    , seasons.goals_against
    , seasons.goal_difference
    , seasons.player_xg_for
    , seasons.player_xg_against
    , seasons.player_xg_difference
    , seasons.team_xg_for
    , seasons.team_xg_against
    , seasons.team_xg_difference
    , seasons.goal_difference_minus_xgoal_difference
    , seasons.shots_for
    , seasons.shots_against
    , seasons.shot_difference

    --- passing
    , seasons.attempted_passes_for
    , seasons.attempted_passes_against
    , seasons.pass_completion_percentage_for
    , seasons.pass_completion_percentage_against
    , seasons.xpass_completion_percentage_for
    , seasons.xpass_completion_percentage_against
    , seasons.passes_completed_over_expected_for
    , seasons.passes_completed_over_expected_against
    , seasons.passes_completed_over_expected_difference
    , seasons.passes_completed_over_expected_p100_for
    , seasons.passes_completed_over_expected_p100_against
    , seasons.avg_vertical_distance_for
    , seasons.avg_vertical_distance_against
    , seasons.avg_vertical_distance_difference

    --- goals added (g+): totals, then by action type
    , seasons.total_goals_added_for
    , seasons.total_goals_added_against
    , seasons.total_goals_added_difference
    , seasons.claiming_num_actions_for
    , seasons.claiming_goals_added_for
    , seasons.claiming_num_actions_against
    , seasons.claiming_goals_added_against
    , seasons.dribbling_num_actions_for
    , seasons.dribbling_goals_added_for
    , seasons.dribbling_num_actions_against
    , seasons.dribbling_goals_added_against
    , seasons.fouling_num_actions_for
    , seasons.fouling_goals_added_for
    , seasons.fouling_num_actions_against
    , seasons.fouling_goals_added_against
    , seasons.interrupting_num_actions_for
    , seasons.interrupting_goals_added_for
    , seasons.interrupting_num_actions_against
    , seasons.interrupting_goals_added_against
    , seasons.passing_num_actions_for
    , seasons.passing_goals_added_for
    , seasons.passing_num_actions_against
    , seasons.passing_goals_added_against
    , seasons.receiving_num_actions_for
    , seasons.receiving_goals_added_for
    , seasons.receiving_num_actions_against
    , seasons.receiving_goals_added_against
    , seasons.shooting_num_actions_for
    , seasons.shooting_goals_added_for
    , seasons.shooting_num_actions_against
    , seasons.shooting_goals_added_against
FROM {{ ref('int_team_season') }} AS seasons
LEFT JOIN {{ ref('dim_teams') }} AS team
    ON seasons.asa_team_id = team.asa_team_id
