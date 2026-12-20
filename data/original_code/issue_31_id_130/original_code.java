private void buildParseTagAnnotations(int jdkMajorVersion, Compilation compilation) throws LogParseException
	{
		CompilationUtil.visitParseTagsOfCompilation(compilation, this);
	}