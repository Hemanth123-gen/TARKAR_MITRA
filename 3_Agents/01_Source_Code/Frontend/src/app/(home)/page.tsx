import CitizenShell from "@/components/citizen/CitizenShell";
import CitizenLogin from "@/components/home/CitizenLogin";
import FiveMoments from "@/components/home/FiveMoments";
import GetApp from "@/components/home/GetApp";
import ProblemHeap from "@/components/home/ProblemHeap";
import ProblemRoute from "@/components/home/ProblemRoute";
import StoryScreen from "@/components/home/StoryScreen";
import Splash from "@/components/site/Splash";

export default function HomePage() {
  return (
    <CitizenShell>
      <ProblemHeap />
      <ProblemRoute />
      <StoryScreen />
      <FiveMoments />
      <GetApp />
      <CitizenLogin />
      <Splash />
    </CitizenShell>
  );
}
