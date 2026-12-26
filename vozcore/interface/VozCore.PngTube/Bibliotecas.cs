using System.Runtime.InteropServices;

// Bibliotecas nativas só da pasta do programa e do Windows, nunca da pasta atual ou do PATH.
[assembly: DefaultDllImportSearchPaths(DllImportSearchPath.AssemblyDirectory | DllImportSearchPath.System32)]
