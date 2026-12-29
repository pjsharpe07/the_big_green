SELECT
    xgoals.asa_player_id
    , xgoals.asa_team_id
    , xgoals.season
    , players.num_teams_in_season
    , players.games_played
    -- not the minutes in asa's goalkeeper_xgoals, which can miss time in goal
    -- (Emmie Allen 2026: 126 there, 138 in every other table)
    , players.minutes_played
    --- shots faced
    , xgoals.shots_faced
    , xgoals.saves
    , xgoals.goals_conceded
    , xgoals.share_headed_shots
    , xgoals.xgoals_gk_faced AS xg_faced
    , xgoals.goals_minus_xgoals_gk AS goals_conceded_over_expected
    --- gplus
    , (
        gplus.claiming_goals_added_raw
        + gplus.fielding_goals_added_raw
        + gplus.handling_goals_added_raw
        + gplus.passing_goals_added_raw
        + gplus.shotstopping_goals_added_raw
        + gplus.sweeping_goals_added_raw
    ) AS total_goals_added

    , (
        gplus.claiming_goals_added_above_avg
        + gplus.fielding_goals_added_above_avg
        + gplus.handling_goals_added_above_avg
        + gplus.passing_goals_added_above_avg
        + gplus.shotstopping_goals_added_above_avg
        + gplus.sweeping_goals_added_above_avg
    ) AS total_goals_added_above_avg

    , gplus.claiming_num_actions
    , gplus.claiming_goals_added_raw AS claiming_goals_added
    , gplus.claiming_goals_added_above_avg
    , gplus.fielding_num_actions
    , gplus.fielding_goals_added_raw AS fielding_goals_added
    , gplus.fielding_goals_added_above_avg
    , gplus.handling_num_actions
    , gplus.handling_goals_added_raw AS handling_goals_added
    , gplus.handling_goals_added_above_avg
    , gplus.passing_num_actions
    , gplus.passing_goals_added_raw AS passing_goals_added
    , gplus.passing_goals_added_above_avg
    , gplus.shotstopping_num_actions
    , gplus.shotstopping_goals_added_raw AS shotstopping_goals_added
    , gplus.shotstopping_goals_added_above_avg
    , gplus.sweeping_num_actions
    , gplus.sweeping_goals_added_raw AS sweeping_goals_added
    , gplus.sweeping_goals_added_above_avg
FROM {{ ref('stg_asa_gk_xgoals') }} AS xgoals
INNER JOIN {{ ref('int_player_team_season') }} AS players
    ON
        xgoals.asa_player_id = players.asa_player_id
        AND xgoals.asa_team_id = players.asa_team_id
        AND xgoals.season = players.season
LEFT JOIN {{ ref('int_gk_gplus_season') }} AS gplus
    ON
        xgoals.asa_player_id = gplus.asa_player_id
        AND xgoals.asa_team_id = gplus.asa_team_id
        AND xgoals.season = gplus.season
-- drops outfield players who filled in as keeper for a few minutes
WHERE players.season_position = 'GK'
