SELECT
    team_id AS asa_team_id
    , CAST(season_name AS INT) AS season
    , count_games
    , attempted_passes_for
    , attempted_passes_against
    , avg_vertical_distance_for
    , avg_vertical_distance_against
    , avg_vertical_distance_difference
    , pass_completion_percentage_for
    , pass_completion_percentage_against
    , passes_completed_over_expected_for
    , passes_completed_over_expected_against
    , passes_completed_over_expected_difference
    , xpass_completion_percentage_for
    , xpass_completion_percentage_against
    , passes_completed_over_expected_p100_for
    , passes_completed_over_expected_p100_against
FROM {{ source('asa', 'team_xpass') }}
WHERE competition = '{{ var("competition") }}'
