WITH games AS (
    SELECT
        asa_team_id
        , season
        -- record (includes knockout games; shootouts count as a win or loss)
        , COUNT(result) AS games_played
        , COUNT(result) FILTER (WHERE NOT knockout_game) AS non_knockout_games_played
        , COUNT(*) FILTER (WHERE result = 'W') AS wins
        , COUNT(*) FILTER (WHERE result = 'D') AS draws
        , COUNT(*) FILTER (WHERE result = 'L') AS losses
        -- (non-knockout games only, don't use asa's team xgoals as those include knockout games)
        , SUM(points)::BIGINT AS points
        , SUM(xpoints_for) AS xpoints_for
        , SUM(xpoints_against) AS xpoints_against

        -- goals / xgoals (includes knockout games)
        -- summed from games, not asa's team_xgoals: its goals are lower than actual scores.
        -- its xgoals match team_xg, but summing keeps every total on the same set of games
        , SUM(goals_for)::BIGINT AS goals_for
        , SUM(goals_against)::BIGINT AS goals_against
        , SUM(player_xg_for) AS player_xg_for
        , SUM(player_xg_against) AS player_xg_against
        , SUM(team_xg_for) AS team_xg_for
        , SUM(team_xg_against) AS team_xg_against
    FROM {{ ref('int_team_games') }}
    GROUP BY asa_team_id, season
)

SELECT
    games.asa_team_id
    , games.season
    , games.games_played
    , games.non_knockout_games_played
    , games.wins
    , games.draws
    , games.losses
    , games.points
    , games.xpoints_for
    , games.xpoints_against
    , games.goals_for
    , games.goals_against
    , games.goals_for - games.goals_against AS goal_difference
    , games.player_xg_for
    , games.player_xg_against
    , games.player_xg_for - games.player_xg_against AS player_xg_difference
    , games.team_xg_for
    , games.team_xg_against
    , (games.team_xg_for - games.team_xg_against) AS team_xg_difference
    --- xgoals
    , xgoals.shots_for
    , xgoals.shots_against
    , xgoals.shot_difference
    , (games.goals_for - games.goals_against)
    - (games.team_xg_for - games.team_xg_against) AS goal_difference_minus_xgoal_difference
    -- xpass
    , xpass.attempted_passes_for
    , xpass.attempted_passes_against
    , xpass.avg_vertical_distance_for
    , xpass.avg_vertical_distance_against
    , xpass.avg_vertical_distance_difference
    , xpass.pass_completion_percentage_for
    , xpass.pass_completion_percentage_against
    , xpass.passes_completed_over_expected_for
    , xpass.passes_completed_over_expected_against
    , xpass.passes_completed_over_expected_difference
    , xpass.xpass_completion_percentage_for
    , xpass.xpass_completion_percentage_against
    , xpass.passes_completed_over_expected_p100_for
    , xpass.passes_completed_over_expected_p100_against
    --- gplus
    -- totals across the seven action types; asa has no shot-stopping type at team level
    , gplus.claiming_goals_added_for
    + gplus.dribbling_goals_added_for
    + gplus.fouling_goals_added_for
    + gplus.interrupting_goals_added_for
    + gplus.passing_goals_added_for
    + gplus.receiving_goals_added_for
    + gplus.shooting_goals_added_for AS total_goals_added_for
    , gplus.claiming_goals_added_against
    + gplus.dribbling_goals_added_against
    + gplus.fouling_goals_added_against
    + gplus.interrupting_goals_added_against
    + gplus.passing_goals_added_against
    + gplus.receiving_goals_added_against
    + gplus.shooting_goals_added_against AS total_goals_added_against
    , total_goals_added_for - total_goals_added_against AS total_goals_added_difference
    , gplus.claiming_num_actions_for
    , gplus.claiming_goals_added_for
    , gplus.claiming_num_actions_against
    , gplus.claiming_goals_added_against
    , gplus.dribbling_num_actions_for
    , gplus.dribbling_goals_added_for
    , gplus.dribbling_num_actions_against
    , gplus.dribbling_goals_added_against
    , gplus.fouling_num_actions_for
    , gplus.fouling_goals_added_for
    , gplus.fouling_num_actions_against
    , gplus.fouling_goals_added_against
    , gplus.interrupting_num_actions_for
    , gplus.interrupting_goals_added_for
    , gplus.interrupting_num_actions_against
    , gplus.interrupting_goals_added_against
    , gplus.passing_num_actions_for
    , gplus.passing_goals_added_for
    , gplus.passing_num_actions_against
    , gplus.passing_goals_added_against
    , gplus.receiving_num_actions_for
    , gplus.receiving_goals_added_for
    , gplus.receiving_num_actions_against
    , gplus.receiving_goals_added_against
    , gplus.shooting_num_actions_for
    , gplus.shooting_goals_added_for
    , gplus.shooting_num_actions_against
    , gplus.shooting_goals_added_against
FROM games
LEFT JOIN {{ ref('stg_asa_team_xgoals') }} AS xgoals
    ON
        games.asa_team_id = xgoals.asa_team_id
        AND games.season = xgoals.season
LEFT JOIN {{ ref('stg_asa_team_xpass') }} AS xpass
    ON
        games.asa_team_id = xpass.asa_team_id
        AND games.season = xpass.season
LEFT JOIN {{ ref('int_team_gplus_season') }} AS gplus
    ON
        games.asa_team_id = gplus.asa_team_id
        AND games.season = gplus.season
