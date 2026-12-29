SELECT
    seasons.asa_player_id
    , player.player_name
    , seasons.asa_team_id
    , team.team_name AS asa_team_name
    , seasons.season
    , seasons.num_teams_in_season

    --- playing time
    , seasons.games_played
    , seasons.minutes_played

    --- shots faced
    , seasons.shots_faced
    , seasons.saves
    , seasons.goals_conceded
    , seasons.share_headed_shots
    , seasons.xg_faced
    , seasons.goals_conceded_over_expected

    --- goals added (g+): totals, then by action type
    , seasons.total_goals_added
    , seasons.total_goals_added_above_avg
    , seasons.claiming_num_actions
    , seasons.claiming_goals_added
    , seasons.claiming_goals_added_above_avg
    , seasons.fielding_num_actions
    , seasons.fielding_goals_added
    , seasons.fielding_goals_added_above_avg
    , seasons.handling_num_actions
    , seasons.handling_goals_added
    , seasons.handling_goals_added_above_avg
    , seasons.passing_num_actions
    , seasons.passing_goals_added
    , seasons.passing_goals_added_above_avg
    , seasons.shotstopping_num_actions
    , seasons.shotstopping_goals_added
    , seasons.shotstopping_goals_added_above_avg
    , seasons.sweeping_num_actions
    , seasons.sweeping_goals_added
    , seasons.sweeping_goals_added_above_avg
FROM {{ ref('int_gk_team_season') }} AS seasons
LEFT JOIN {{ ref('dim_players') }} AS player
    ON seasons.asa_player_id = player.asa_player_id
LEFT JOIN {{ ref('dim_teams') }} AS team
    ON seasons.asa_team_id = team.asa_team_id
