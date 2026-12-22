SELECT
    c.TABLE_NAME AS TableName,
    c.ORDINAL_POSITION AS ColumnPosition,
    c.COLUMN_NAME AS ColumnName,
    c.COLUMN_TYPE AS DataType,
    c.IS_NULLABLE AS IsNullable,
    c.COLUMN_KEY AS ColumnKey,
    c.COLUMN_DEFAULT AS DefaultValue,
    k.REFERENCED_TABLE_NAME AS ReferencedTable,
    k.REFERENCED_COLUMN_NAME AS ReferencedColumn
FROM information_schema.COLUMNS c
LEFT JOIN information_schema.KEY_COLUMN_USAGE k
    ON c.TABLE_SCHEMA = k.TABLE_SCHEMA
    AND c.TABLE_NAME = k.TABLE_NAME
    AND c.COLUMN_NAME = k.COLUMN_NAME
    AND k.REFERENCED_TABLE_NAME IS NOT NULL
WHERE c.TABLE_SCHEMA = 'airbnb_nyc'
    AND c.TABLE_NAME IN (
        'hosts',
        'listings',
        'amenities',
        'listing_amenities',
        'calendar',
        'reviews'
    )
ORDER BY c.TABLE_NAME, c.ORDINAL_POSITION;