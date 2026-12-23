SELECT 
	  asa_player_id
	, season_name
	, player_name
	, nationality
	, primary_general_position
	, secondary_general_position
	, primary_broad_position
	, secondary_broad_position
	, birth_date
	, height_ft
	, height_in
	, height_ft * 12 + height_in AS height_total_in
	, competition
	, CASE json_type(season_name::JSON)
		WHEN 'ARRAY'   THEN from_json(season_name::JSON, '["INTEGER"]')       -- ["2023","2024"] -> [2023, 2024]
		WHEN 'VARCHAR' THEN [CAST(season_name::JSON ->> '$' AS INTEGER)]      -- "2024"          -> [2024]
		ELSE []::INTEGER[]                                                    -- {}              -> []
	END AS seasons
from {{ ref('stg_asa_players') }}
