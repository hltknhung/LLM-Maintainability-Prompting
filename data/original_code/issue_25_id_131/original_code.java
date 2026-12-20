private static String createJavapTaskFromArguments(String fqClassName, String[] args) throws Exception
	{
		String byteCodeString = null;

		if (classJavapTask != null)
		{

			Constructor<?> constructor = classJavapTask.getDeclaredConstructor();
			Object javapObject = constructor.newInstance();

			Method methodSetLog = classJavapTask.getMethod("setLog", OutputStream.class);
			Method methodHandleOptions = classJavapTask.getMethod("handleOptions", String[].class);
			Method methodCall = classJavapTask.getMethod("call");

			try (ByteArrayOutputStream baos = new ByteArrayOutputStream(BUFFER_SIZE))
			{
				methodSetLog.invoke(javapObject, baos);
				methodHandleOptions.invoke(javapObject, new Object[] { args });
				methodCall.invoke(javapObject);

				byteCodeString = baos.toString();
			}
		}
		return byteCodeString;
	}