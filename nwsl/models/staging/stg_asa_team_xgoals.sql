SELECT
    team_id AS asa_team_id
    , CAST(season_name AS INT) AS season
    , count_games
    , points
    , xpoints
    , goals_for
    , goals_against
    , goal_difference
    , shots_for
    , shots_against
    , shots_for - shots_against AS shot_difference
    , xgoals_for
    , xgoals_against
    , xgoal_difference
    , goal_difference_minus_xgoal_difference
FROM {{ source('asa', 'team_xgoals') }}
WHERE competition = '{{ var("competition") }}'
