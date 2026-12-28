WITH goals_added AS (
    SELECT
        team_id AS asa_team_id
        , CAST(season_name AS INT) AS season
        , minutes AS asa_gplus_minutes
        , UNNEST(data) AS action_type_data
    FROM {{ source('asa', 'team_goals_added') }}
    WHERE competition = '{{ var("competition") }}'
)

SELECT
    goals_added.asa_team_id
    , goals_added.season
    , goals_added.asa_gplus_minutes
    , LOWER(action_type_data.action_type) AS action_type
    , action_type_data.num_actions_for
    , action_type_data.goals_added_for
    , action_type_data.num_actions_against
    , action_type_data.goals_added_against
FROM goals_added
