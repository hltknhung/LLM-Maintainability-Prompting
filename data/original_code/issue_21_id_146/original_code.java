private static String convertAlterTableMulti(String convertedText, SqlStatement sqlStatement,
      String tableName) {
    Matcher addColumnMatcher = ADD_COLUMN_PATTERN.matcher(convertedText);
    if (addColumnMatcher.find()) {
      convertedText = addColumnMatcher.replaceAll(
          "\nALTER TABLE `" + tableName + "` ADD COLUMN `${columnName}`${subStatement};");
    }
    Matcher modifyColumnMatcher = MODIFY_COLUMN_PATTERN.matcher(convertedText);
    if (modifyColumnMatcher.find()) {
      convertedText = modifyColumnMatcher.replaceAll(
          "\nALTER TABLE `" + tableName + "` MODIFY COLUMN `${columnName}`${subStatement};");
    }
    Matcher changeMatcher = CHANGE_PATTERN.matcher(convertedText);
    if (changeMatcher.find()) {
      convertedText = changeMatcher.replaceAll("\nALTER TABLE `" + tableName
          + "` CHANGE `${oldColumnName}` `${newColumnName}` ${subStatement};");
    }

    Matcher dropColumnMatcher = DROP_COLUMN_PATTERN.matcher(convertedText);
    if (dropColumnMatcher.find()) {
      convertedText = dropColumnMatcher.replaceAll(
          "\nALTER TABLE `" + tableName + "` DROP `${columnName}`;");
    }
    Matcher addKeyMatcher = ADD_KEY_PATTERN.matcher(convertedText);
    if (addKeyMatcher.find()) {
      convertedText = addKeyMatcher.replaceAll(
          "\nALTER TABLE `" + tableName + "` ADD ${indexType} `" + tableName
              + "_${indexName}` ${subStatement};");
      convertedText = removePrefixIndex(convertedText);
    }
    Matcher addIndexMatcher = ADD_INDEX_PATTERN.matcher(convertedText);
    if (addIndexMatcher.find()) {
      convertedText = addIndexMatcher.replaceAll(
          "\nALTER TABLE `" + tableName + "` ADD ${indexType} `" + tableName
              + "_${indexName}` ${subStatement};");
      convertedText = removePrefixIndex(convertedText);
    }
    Matcher dropIndexMatcher = DROP_INDEX_PATTERN.matcher(convertedText);
    if (dropIndexMatcher.find()) {
      convertedText = dropIndexMatcher.replaceAll(
          "\nALTER TABLE `" + tableName + "` DROP INDEX `" + tableName + "_${indexName}`;");
    }
    return convertedText;
  }